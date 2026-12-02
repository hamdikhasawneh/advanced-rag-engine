"""Grounded Qwen answer generation with per-claim source validation."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import threading
import time
import unicodedata
import uuid
from pathlib import Path
from typing import Any

import requests

from environment import ROOT, configure

configure()

import torch

from ingest import VERSION as INGEST_VERSION
from ingest import registry
from retrieval import SharedIndex
from routing import resolve


torch.set_num_threads(4)

VERSION = "qwen-source-blocks-3"
MODEL_NAME = "qwen2.5:3b"
MODEL_ENDPOINT = "http://127.0.0.1:11434"
EXPECTED_MANUAL_IDS = {
    "bmw_adas_2024",
    "ford_bronco_2024",
    "ford_mustang_mache_2024",
    "porsche_cayenne_quickstart",
    "toyota_land_cruiser_2027_assistance",
}
MAX_QUESTION_LENGTH = 1200
MAX_CLAIMS = 8
MAX_SOURCES_PER_CLAIM = 3
MAX_PROMPT_BYTES = 24000
ANSWER_PROMPT = """Usually one block per vehicle suffices. Exclude background, settings menus and adjacent topics. Set incomplete=false when every requested detail is answered. Select the smallest set of source blocks that directly answers every part of the current question.
Select the condition for a WHEN question, the action for a HOW question, and the stated reason for a WHY question.
For each vehicle independently select all needed prerequisites, restrictions, procedure and outcome.
A general feature description cannot establish a requested number, guarantee or capability.
Return an empty list for a vehicle if its evidence does not answer. Mark incomplete if any requested part lacks evidence.
Use only the block IDs offered for that vehicle. The application displays the blocks with citations."""
def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def latest_corpus() -> dict[str, Any]:
    files = sorted((ROOT / "results").glob("ingestion-*.json"))
    if not files:
        raise FileNotFoundError("The isolated ingestion corpus is missing.")
    corpus = json.loads(files[-1].read_text(encoding="utf-8"))
    if corpus.get("version") != INGEST_VERSION:
        raise RuntimeError("The isolated ingestion version changed; rebuild this copy's corpus.")
    current_hashes = [
        (row["manual_id"], row["sha256"]) for row in registry()
    ]
    corpus_hashes = [
        (row["manual_id"], row["sha256"]) for row in corpus["manuals"]
    ]
    if current_hashes != corpus_hashes:
        raise RuntimeError("A source PDF changed; refresh the isolated corpus before answering.")
    if {row["manual_id"] for row in corpus["manuals"]} != EXPECTED_MANUAL_IDS:
        raise RuntimeError("The isolated corpus must contain all five expected manuals.")
    return corpus


def source_blocks(evidence):
    """Split distinct labeled procedures, retaining shared lead-in and source offsets."""
    blocks = {}
    for source_id, unit in evidence.items():
        raw = unit["text"]
        headings = list(re.finditer(r"(?<=[.!?])\s+(?=[A-Z][^.:!?]{2,65}: )", raw))
        starts = [0] + [m.end() for m in headings if not raw[m.end():].lower().startswith(("note:", "warning:", "caution:"))]
        outer = list(zip(starts, starts[1:] + [len(raw)]))
        number = 0
        for outer_index,(left,right) in enumerate(outer):
            paragraph = raw[left:right]
            # Keep procedures, lists and their warnings intact. Split descriptive prose
            # at a new explicit subject, never before a pronoun or a linked restriction.
            boundaries = [left]
            if not re.search(r"(?:^| )\d+[.)] |[\u2022\u25cf]|\b(?:prerequisites|steps):", paragraph,re.I):
                for m in re.finditer(r"(?<=[.!?])\s+(?=(?:The (?:engine|system|vehicle|ignition)|Press the|To (?:set|turn|activate|change))\b)",paragraph):
                    if m.start()>70:
                        boundaries.append(left+m.end())
            for start,end in zip(boundaries,boundaries[1:]+[right]):
                spans = [(start,end)]
                if outer_index and re.search(r"\b(?:must|required|only if)\b",raw[:starts[1]],re.I):
                    spans.insert(0,(0,starts[1]))
                if raw.rstrip().endswith("If equipped.") and end < len(raw.rstrip()):
                    spans.append((raw.rindex("If equipped."),len(raw)))
                text = display_text(raw,spans)
                number += 1
                blocks[f"{source_id}_{number}"] = dict(source_id=source_id, manual_id=unit["manual_id"],
                    section=unit["section"], spans=spans, text=text)
    return blocks


def display_text(raw, spans):
    text = " ".join(raw[a:b].strip() for a,b in spans)
    text = re.sub(r"[\u25a0\u25cf\u25b6\u2022\uf06c]", " ", text)
    return " ".join(text.split())


def quantity_supported(question, text):
    dimensions = [
        (r"driving range|how far|how many (?:miles|kilomet)", r"mi(?:les?)?|km|kilometers?|ft|feet|inches|cm|m"),
        (r"torque|tightening specification", r"lb[.]?[- ]?ft|nm|n[.]?m"),
        (r"how many seconds|how long.*(?:take|wait)|time interval", r"seconds?|minutes?|hours?"),
        (r"temperature in degrees", r"degrees?|[\u00b0]\s*[fc]"),
    ]
    for intent,units in dimensions:
        if re.search(intent,question,re.I) and not re.search(r"\d+(?:[.]\d+)?\s*(?:"+units+r")\b",text,re.I):
            return False
    return True


def materialize(selected, blocks, evidence, route):
    claims, rejected = [], []
    for doc in route["manual_ids"]:
        ids = selected.get(doc, [])
        if not isinstance(ids,list) or any(not isinstance(k,str) or k not in blocks or
                                          blocks[k]["manual_id"] != doc for k in ids):
            rejected.append({"manual_id": doc, "reason": "Invalid block ownership"})
            continue
        by_source = {}
        for key in sorted(dict.fromkeys(ids), key=list(blocks).index):
            block = blocks[key]
            by_source.setdefault(block["source_id"],set()).update(block["spans"])
        for source_id, intervals in by_source.items():
            spans = sorted(intervals)
            text = display_text(evidence[source_id]["text"],spans)
            if not quantity_supported(route.get("query",""),text):
                rejected.append({"manual_id":doc,"reason":"Requested quantity lacks an explicit matching unit"})
                continue
            claims.append(dict(text=text, manual_id=doc, source_ids=[source_id],source_spans=spans))
    return claims, rejected


class Pipeline:
    def __init__(self) -> None:
        self.http = requests.Session()
        self.http.trust_env = False
        response = self.http.get(MODEL_ENDPOINT + "/api/tags", timeout=(3, 10))
        response.raise_for_status()
        self.model_record = next(
            (
                model for model in response.json().get("models", [])
                if model.get("name") == MODEL_NAME
            ),
            None,
        )
        if self.model_record is None:
            raise RuntimeError(
                f"Existing local model {MODEL_NAME} is unavailable; no download was attempted."
            )
        self.corpus = latest_corpus()
        self.manuals = self.corpus["manuals"]
        self.manual_by_id = {manual["manual_id"]: manual for manual in self.manuals}
        self.index = SharedIndex(self.corpus)
        self.lock = threading.RLock()
        self.prompt_sha256 = _sha256(ANSWER_PROMPT)
        self.options = {
            "temperature": 0,
            "num_ctx": 4096,
            "num_thread": 6,
            "num_batch": 128,
        }

    def _generate(
        self,
        question: str,
        route: dict[str, Any],
        evidence: dict[str, dict[str, Any]],
        record: dict[str, Any],
    ) -> dict[str, Any]:
        blocks = source_blocks(evidence)
        passages = "\n".join(f"[{k}] {v['manual_id']} | {v['section']} | {v['text']}" for k,v in blocks.items())
        user_content = f"Current question: {question}\nResolved topic: {route['query']}\n{passages}"
        entries = {}
        for doc in route["manual_ids"]:
            ids = [key for key, block in blocks.items() if block["manual_id"] == doc]
            entries[doc] = {"type":"array","maxItems":min(4,len(ids)),
                            "items":{"type":"string", **({"enum":ids} if ids else {})}}
        schema = {"type":"object","properties":{"selected":{"type":"object","properties":entries,
                  "required":list(entries),"additionalProperties":False},"incomplete":{"type":"boolean"}},
                  "required":["selected","incomplete"],"additionalProperties":False}
        if len(user_content.encode("utf-8")) > MAX_PROMPT_BYTES:
            raise ValueError("Retrieved passages exceed the bounded generation prompt.")
        payload = {
            "model": MODEL_NAME,
            "stream": False,
            "keep_alive": "2h",
            "messages": [
                {"role": "system", "content": ANSWER_PROMPT},
                {"role": "user", "content": user_content},
            ],
            "options": dict(self.options, num_predict=220),
            "format": schema,
        }
        started = time.perf_counter()
        response = self.http.post(
            MODEL_ENDPOINT + "/api/chat",
            json=payload,
            timeout=(5, 120),
        )
        response.raise_for_status()
        body = response.json()
        elapsed = time.perf_counter() - started
        record.setdefault("inference_calls", []).append({
            "stage": "grounded_answer_generation",
            "seconds": elapsed,
            "model": body.get("model"),
            "prompt_eval_count": body.get("prompt_eval_count"),
            "eval_count": body.get("eval_count"),
            "done_reason": body.get("done_reason"),
            "prompt_sha256": _sha256(user_content),
            "response_sha256": _sha256(body.get("message", {}).get("content", "")),
        })
        if body.get("error") or not body.get("done") or body.get("done_reason") == "length":
            raise ValueError("The local generator returned an incomplete response.")
        result = json.loads(body["message"]["content"])
        if not isinstance(result.get("selected"), dict) or type(result.get("incomplete")) is not bool:
            raise ValueError("Invalid source selection")
        return result

    def _format_answer(
        self,
        route: dict[str, Any],
        evidence: dict[str, dict[str, Any]],
        claims: list[dict[str, Any]],
        insufficient_evidence: bool,
        rejected: list[dict[str, str]],
    ) -> tuple[str, list[dict[str, Any]], str]:
        if not claims:
            note = (
                "I couldn't establish an answer from the supplied manual passages."
                if not rejected
                else "I couldn't safely verify a claim from the retrieved manual passages."
            )
            return note, [], "insufficient_evidence"

        comparison = route["comparison"] or len(route["manual_ids"]) > 1
        lines = []
        citations = []
        is_list_question = bool(
            re.search(
                r"\b(?:conditions?|prerequisites?|requirements?|steps?)\b",
                route["query"],
                re.I,
            )
        )
        if not comparison and len(claims) > 1 and is_list_question:
            lines.append("The manual lists these conditions:")
        for claim in claims:
            sources = [evidence[source_id] for source_id in claim["source_ids"]]
            pages = sorted({
                page for source in sources for page in source.get("pdf_pages", [])
            })
            if not pages:
                raise ValueError("A generated claim has no PDF page provenance.")
            manual = self.manual_by_id[claim["manual_id"]]
            page_label = "p." if len(pages) == 1 else "pp."
            citation = (
                f"{manual['name']}, PDF {page_label} "
                f"{', '.join(str(page) for page in pages)}"
            )
            if comparison:
                lines.append(f"- **{manual['vehicle']}:** {claim['text']} [{citation}]")
            elif len(claims) > 1:
                lines.append(f"- {claim['text']} [{citation}]")
            else:
                lines.append(f"{claim['text']} [{citation}]")
            for source_id in claim["source_ids"]:
                unit = evidence[source_id]
                citations.append({
                    "manual_id": claim["manual_id"],
                    "manual_name": unit["manual_name"],
                    "source_id": source_id,
                    "unit_id": unit["unit_id"],
                    "pdf_pages": sorted(set(unit.get("pdf_pages", []))),
                    "claim": claim["text"],
                })

        incomplete = insufficient_evidence or bool(rejected)
        covered_manuals = {claim["manual_id"] for claim in claims}
        if len(route["manual_ids"]) > 1 and covered_manuals != set(route["manual_ids"]):
            incomplete = True
        if incomplete:
            lines.append(
                "The retrieved passages do not establish every requested detail."
            )
        status = "partial_answer" if incomplete else "grounded_answer"
        return "\n\n".join(lines), citations, status

    def ask(
        self,
        question: str,
        history: list[dict[str, Any]] | None = None,
        cancelled: Any = None,
        persist: bool = True,
    ) -> dict[str, Any]:
        with self.lock:
            return self._ask(question, history or [], cancelled or (lambda: False), persist)

    def _ask(
        self,
        question: str,
        history: list[dict[str, Any]],
        cancelled: Any,
        persist: bool,
    ) -> dict[str, Any]:
        started = time.perf_counter()
        question = " ".join(str(question or "").split())
        record: dict[str, Any] = {
            "question": question,
            "pipeline_version": VERSION,
            "corpus_sha256": self.corpus["corpus_sha256"],
            "model_name": MODEL_NAME,
            "model_digest": self.model_record["digest"],
            "prompt_sha256": self.prompt_sha256,
            "inference_calls": [],
        }

        def finish(answer: str, status: str, **extras: Any) -> dict[str, Any]:
            record.update(
                answer=answer,
                status=status,
                seconds=time.perf_counter() - started,
                **extras,
            )
            if persist:
                record["record_path"] = self.save_record(record)
            return record

        if not question:
            return finish("Please ask about the supplied vehicle manuals.", "empty")
        if len(question) > MAX_QUESTION_LENGTH:
            return finish("Please shorten your question to 1,200 characters.", "invalid")
        if cancelled():
            return finish("Request cancelled.", "cancelled")
        route = resolve(question, history, self.manuals)
        record["route"] = route
        if not route["manual_ids"]:
            names = ", ".join(manual["vehicle"] for manual in self.manuals)
            return finish(f"Please specify one of the indexed manuals: {names}.", "clarification")

        try:
            retrieval = self.index.retrieve(route)
            record["retrieval"] = retrieval
            record["searched_manuals"] = list(route["manual_ids"])
            evidence = retrieval.get("evidence", {})
            if not evidence:
                return finish(
                    "The indexed manual passages do not establish an answer to that question.",
                    "insufficient_evidence",
                )
            generated = self._generate(question, route, evidence, record)
            record["selection"] = generated
            claims, rejected = materialize(generated["selected"], source_blocks(evidence), evidence, route)
            record["accepted_claims"] = claims
            record["rejected_claims"] = rejected
            if cancelled():
                return finish("Request cancelled.", "cancelled")
            answer, citations, status = self._format_answer(
                route,
                evidence,
                claims,
                generated["incomplete"],
                rejected,
            )
            record["citations"] = citations
            return finish(answer, status)
        except (
            requests.RequestException,
            ValueError,
            KeyError,
            TypeError,
            RuntimeError,
        ) as exc:
            record["error"] = str(exc)
            return finish(
                "I couldn't complete a grounded answer. Please retry or narrow the question.",
                "error",
            )

    @staticmethod
    def save_record(record: dict[str, Any]) -> str:
        results = ROOT / "results"
        results.mkdir(parents=True, exist_ok=True)
        filename = (
            "question-"
            + dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            + "-"
            + uuid.uuid4().hex[:6]
            + ".json"
        )
        path = results / filename
        with path.open("x", encoding="utf-8") as stream:
            json.dump(record, stream, ensure_ascii=False, indent=2)
        return str(path)
