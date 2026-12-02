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
from routing import resolve, conversational_reply
from answer_support import align, answer_type
from adaptive_answer import answer_intent, validate_claim


torch.set_num_threads(4)

from grounding import source_blocks, materialize, quantity_supported, requested_parts, evaluate_selection, applicable_slots, block_limit

VERSION = "adaptive-grounded-generative-rag-1"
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
ANSWER_PROMPT = """Select verbatim source blocks. Their complete text will be displayed to the user.
For each requested part and vehicle select the smallest sufficient block. Add another only for a necessary condition or step. Reuse a block if it answers two parts.
Distinguish lock from unlock, activation from cancellation, and a reason from a feature description. Include relevant restrictions. Exclude related operations or menus.
Return [] for an unsupported part. Never infer a guarantee from an estimate."""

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
        parts = requested_parts(question)
        user_content += "\nRequested parts:\n" + "\n".join(
            f"part{i}: {part}" for i,part in enumerate(parts,1))
        route["slots"] = applicable_slots(parts, [self.manual_by_id[d] for d in route["manual_ids"]])
        entries = {}
        for doc in route["manual_ids"]:
            ids = [k for k,v in blocks.items() if v["manual_id"] == doc]
            slots = {f"part{i}":{"type":"array","maxItems":min(block_limit(parts[i-1]),len(ids)),
                     "items":{"type":"string",**({"enum":ids} if ids else {})}}
                     for i in (slot+1 for slot in route["slots"][doc])}
            entries[doc] = {"type":"object","properties":slots,"required":list(slots),
                            "additionalProperties":False}
        schema = {"type":"object","properties":entries,"required":list(entries),
                  "additionalProperties":False}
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
        if not isinstance(result,dict) or any(not isinstance(result.get(doc),dict) for doc in entries):
            raise ValueError("Invalid per-vehicle selection")
        return result

    def _synthesize(
        self,
        question: str,
        intent: str,
        route: dict[str, Any],
        evidence: dict[str, dict[str, Any]],
        record: dict[str, Any],
    ) -> list[dict[str, Any]]:
        passages = "\n".join(
            f"[{source_id}] {source['manual_name']} | PDF p. {', '.join(map(str, source.get('pdf_pages', [])))} | {source['section']} | {source['text']}"
            for source_id, source in evidence.items()
        )
        if intent == "comparison":
            instruction = "Write a concise vehicle-by-vehicle comparison. Identify supported similarities and differences, practical significance, and unavailable information. Do not infer that a missing feature is absent."
        elif intent == "synthesis":
            instruction = "Synthesize only conclusions logically supported by multiple passages. Separate facts and conclusions. Do not infer a cause or relationship unless the sources support it."
        else:
            instruction = (
                "Explain the supported relationship in natural language. "
                "One clear sentence is sufficient when the source supports only one relationship. "
                "Preserve conditions, qualifications, warnings and component identity."
            )
        prompt = (
            "Answer only from the supplied evidence. " + instruction +
            "\nUse no external knowledge. Keep every claim tied to source IDs. "
            "Return 1 to 6 concise claims. Never invent numbers, guarantees, components or vehicle ownership."
        )
        evidence_ids = list(evidence)
        claim_schema = {
            "type": "object",
            "properties": {
                "claims": {
                    "type": "array",
                    "maxItems": 6,
                    "items": {
                        "type": "object",
                        "properties": {
                            "text": {"type": "string"},
                            "source_ids": {
                                "type": "array",
                                "minItems": 1,
                                "maxItems": 3,
                                "items": {"type": "string", "enum": evidence_ids},
                            },
                        },
                        "required": ["text", "source_ids"],
                        "additionalProperties": False,
                    },
                }
            },
            "required": ["claims"],
            "additionalProperties": False,
        }
        payload = {
            "model": MODEL_NAME,
            "stream": False,
            "keep_alive": "2h",
            "messages": [
                {"role": "system", "content": prompt},
                {"role": "user", "content": f"Intent: {intent}\nQuestion: {question}\nEvidence:\n{passages}"},
            ],
            "options": dict(self.options, num_predict=500),
            "format": claim_schema,
        }
        started = time.perf_counter()
        response = self.http.post(MODEL_ENDPOINT + "/api/chat", json=payload, timeout=(5, 120))
        response.raise_for_status()
        body = response.json()
        elapsed = time.perf_counter() - started
        record.setdefault("inference_calls", []).append({
            "stage": "adaptive_synthesis",
            "seconds": elapsed,
            "model": body.get("model"),
            "prompt_eval_count": body.get("prompt_eval_count"),
            "eval_count": body.get("eval_count"),
            "done_reason": body.get("done_reason"),
            "prompt_sha256": _sha256(str(payload["messages"])),
            "response_sha256": _sha256(body.get("message", {}).get("content", "")),
        })
        record["adaptive_synthesis_raw"] = body.get("message", {}).get("content", "")
        if body.get("error") or not body.get("done") or body.get("done_reason") == "length":
            raise ValueError("The adaptive generator returned an incomplete response.")
        result = json.loads(body["message"]["content"])
        claims = result.get("claims", []) if isinstance(result, dict) else []
        return [
            validated for claim in claims
            if (validated := validate_claim(
                claim,
                evidence,
                self.manual_by_id,
                route["manual_ids"],
            ))
        ]

    def _format_synthesized(
        self,
        claims: list[dict[str, Any]],
        evidence: dict[str, dict[str, Any]],
        intent: str,
        route: dict[str, Any],
    ) -> tuple[str, list[dict[str, Any]], str]:
        if not claims:
            return (
                "The retrieved passages support related information, but they do not establish a sufficiently grounded answer to this question.",
                [],
                "insufficient_evidence",
            )
        lines = []
        citations = []
        comparison = intent == "comparison" or route["comparison"]
        for claim in claims:
            sources = [evidence[source_id] for source_id in claim["source_ids"]]
            pages = sorted({page for source in sources for page in source.get("pdf_pages", [])})
            manual_ids = list(dict.fromkeys(source["manual_id"] for source in sources))
            labels = [self.manual_by_id[manual_id]["vehicle"] for manual_id in manual_ids]
            citation_labels = [
                f"{source['manual_name']}, PDF pp. {', '.join(map(str, sorted(set(source.get('pdf_pages', [])))))}"
                if len(source.get("pdf_pages", [])) > 1
                else f"{source['manual_name']}, PDF p. {source.get('pdf_pages', ['?'])[0]}"
                for source in sources
            ]
            citation_text = "; ".join(dict.fromkeys(citation_labels))
            lines.append(f"- {claim['text']} [{citation_text}]")
            citations.append({
                "manual_id": manual_ids[0],
                "manual_name": sources[0]["manual_name"],
                "source_id": claim["source_ids"][0],
                "unit_id": sources[0]["unit_id"],
                "pdf_pages": pages,
                "claim": claim["text"],
            })
        return "\n".join(lines), citations, "grounded_answer"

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

        incomplete = insufficient_evidence
        covered_manuals = {claim["manual_id"] for claim in claims}
        if len(route["manual_ids"]) > 1 and covered_manuals != set(route["manual_ids"]):
            incomplete = True
        for doc in route["manual_ids"]:
            if comparison and doc not in covered_manuals:
                lines.append(f"{self.manual_by_id[doc]['vehicle']}: insufficient evidence.")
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
        social = conversational_reply(question)
        if social:
            return finish(social,"conversation",citations=[])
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
            intent = answer_intent(question)
            record["answer_intent"] = intent
            if intent != "direct":
                accepted_claims, rejected_claims, missing_parts = evaluate_selection(
                    generated,
                    requested_parts(question),
                    source_blocks(evidence),
                    evidence,
                    route,
                    aligner=align,
                )
                record["accepted_claims"] = accepted_claims
                record["rejected_claims"] = rejected_claims
                record["missing_parts"] = missing_parts
                synthesized = self._synthesize(question, intent, route, evidence, record)
                if intent == "explanation" and not synthesized and accepted_claims:
                    synthesized = [
                        {
                            "text": claim["text"],
                            "source_ids": claim["source_ids"],
                        }
                        for claim in accepted_claims[:3]
                    ]
                record["synthesized_claims"] = synthesized
                if cancelled():
                    return finish("Request cancelled.", "cancelled")
                answer, citations, status = self._format_synthesized(
                    synthesized,
                    evidence,
                    intent,
                    route,
                )
                record["citations"] = citations
                return finish(answer, status)
            claims, rejected, missing = evaluate_selection(generated, requested_parts(question), source_blocks(evidence), evidence, route, aligner=align)
            record["missing_parts"] = missing
            record["accepted_claims"] = claims
            record["rejected_claims"] = rejected
            if cancelled():
                return finish("Request cancelled.", "cancelled")
            answer, citations, status = self._format_answer(
                route,
                evidence,
                claims,
                bool(missing),
                rejected,
            )
            if missing and not claims:
                kind=answer_type(missing[0]["part"])
                detail={"price":"the requested price","duration":"the requested time","count":"the requested count","distance":"the requested distance","speed":"the requested speed"}.get(kind,"that information")
                universal=re.search(
                    r"\b(?:every|each|all models?|all vehicles?|across (?:all|every)|universally)\b",
                    missing[0]["part"],
                    re.I,
                )
                if universal:
                    answer="The supplied manual passages do not establish a universal or every-vehicle answer to this question."
                else:
                    answer=f"The supplied manual passages do not specify {detail}."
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
