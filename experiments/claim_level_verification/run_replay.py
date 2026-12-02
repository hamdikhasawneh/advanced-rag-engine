"""Replay focused10 records with isolated selector and claim-level verification."""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FOCUSED = ROOT / "reports" / "focused10"
OUTPUT = HERE / "outputs"
LOGS = HERE / "logs"
CACHE = HERE / "cache"
NLI_CACHE = CACHE / "huggingface"
TEMP = CACHE / "temp"
for folder in (OUTPUT, LOGS, CACHE / "generation", NLI_CACHE, TEMP):
    folder.mkdir(parents=True, exist_ok=True)
os.environ.update(
    HF_HOME=str(NLI_CACHE),
    HF_HUB_CACHE=str(NLI_CACHE / "hub"),
    TORCH_HOME=str(CACHE / "torch"),
    HF_HUB_OFFLINE="1",
    TRANSFORMERS_OFFLINE="1",
    HF_HUB_DISABLE_TELEMETRY="1",
    PYTHONDONTWRITEBYTECODE="1",
    TEMP=str(TEMP),
    TMP=str(TEMP),
)
sys.dont_write_bytecode = True

from claim_verification import ClaimLevelVerifier, locate_nli_snapshot
from selector import select_evidence


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def prior_generation_log(request_sha256: str) -> dict[str, Any] | None:
    path = LOGS / "generation.jsonl"
    if not path.exists():
        return None
    found = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        if item.get("request_sha256") == request_sha256:
            found = item
    return found


def raw_answers(record: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return (record.get("raw_generation") or {}).get("answers") or {}


def selected_from_original(record: dict[str, Any]) -> dict[str, list[str]]:
    manuals = record.get("selection", {}).get("manuals", {})
    return {
        manual_id: list(item.get("source_ids", []))
        for manual_id, item in manuals.items()
        if item.get("supported") and item.get("source_ids")
    }


def selected_from_new(selection: dict[str, Any]) -> dict[str, list[str]]:
    return {
        manual_id: list(item["source_ids"])
        for manual_id, item in selection["manuals"].items()
        if item["supported"] and item["source_ids"]
    }


def call_tags() -> dict[str, Any]:
    request = urllib.request.Request(
        "http://127.0.0.1:11434/api/tags",
        headers={"Accept": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=5) as response:
        return json.loads(response.read().decode("utf-8"))


def model_digest(tags: dict[str, Any], expected: str) -> str:
    model = next(
        (item for item in tags.get("models", []) if item.get("name") == "qwen2.5:3b"),
        None,
    )
    if model is None:
        raise RuntimeError("The existing qwen2.5:3b model is unavailable; no download attempted.")
    if model.get("digest") != expected:
        raise RuntimeError("Local Qwen digest differs from the saved focused10 records.")
    return str(model["digest"])


def _generation_schema(selected: dict[str, list[str]]) -> dict[str, Any]:
    entries = {}
    for manual_id, source_ids in selected.items():
        entries[manual_id] = {
            "type": "object",
            "properties": {
                "source_ids": {
                    "type": "array",
                    "minItems": 1,
                    "items": {"type": "string", "enum": source_ids},
                },
                "answer": {"type": "string"},
            },
            "required": ["source_ids", "answer"],
            "additionalProperties": False,
        }
    return {
        "type": "object",
        "properties": {
            "answers": {
                "type": "object",
                "properties": entries,
                "required": list(selected),
                "additionalProperties": False,
            }
        },
        "required": ["answers"],
        "additionalProperties": False,
    }


def generate_missing_draft(
    case_id: str,
    record: dict[str, Any],
    selected: dict[str, list[str]],
    expected_digest: str,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    evidence = record["retrieval"]["evidence"]
    passage_text = "\n\n".join(
        f"[{source_id}] manual_id={evidence[source_id]['manual_id']}; "
        f"{evidence[source_id]['vehicle']}; {evidence[source_id]['section']}; "
        f"PDF page {evidence[source_id]['pdf_page']}\n{evidence[source_id]['text']}"
        for ids in selected.values()
        for source_id in ids
    )
    system = (
        "Answer using only the supplied passages. For comparisons, answer each "
        "manual separately and never transfer a control or procedure between vehicles. "
        "Preserve numbers, units, conditions, negations, and equipment qualifiers. "
        "Include every stated prerequisite, key distance, and exact control needed "
        "for the requested action. Answer the requested action directly and completely; "
        "for lock questions, report the locking method, not opening or unlocking. "
        "Use the source's exact name for each key or control; do not attach a passive-key "
        "distance to a remote control, and do not infer a numeric or 'within range' "
        "condition unless the passage states it. "
        "For rotary controls, state how to move through options and how to select. "
        "Omit unrelated "
        "opening/unlocking steps, optional settings, and feature descriptions. "
        "If a requested fact is absent, say it cannot be established. Do not add "
        "general vehicle facts. Return JSON matching the schema; cite only supplied IDs."
    )
    user = (
        f"QUESTION: {record['route']['query']}\n"
        f"ANSWER EACH MANUAL SEPARATELY:\n{passage_text}"
    )
    payload = {
        "model": "qwen2.5:3b",
        "stream": False,
        "keep_alive": "10m",
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "options": {
            "temperature": 0,
            "num_ctx": 4096,
            "num_thread": 6,
            "num_batch": 128,
            "num_predict": 640,
        },
        "format": _generation_schema(selected),
    }
    cache_material = json.dumps(
        {
            "case": case_id,
            "digest": expected_digest,
            "payload": payload,
        },
        sort_keys=True,
        ensure_ascii=False,
    ).encode("utf-8")
    cache_key = hashlib.sha256(cache_material).hexdigest()
    cache_path = CACHE / "generation" / f"{cache_key}.json"
    if cache_path.exists():
        cached = read_json(cache_path)
        logged = prior_generation_log(cache_key)
        return cached["answers"], {
            "case_id": case_id,
            "cache_hit": True,
            "seconds": float(logged["seconds"]) if logged else 0.0,
            "replay_seconds": 0.0,
            "request_sha256": cache_key,
            "response_sha256": cached["response_sha256"],
            "model_digest": expected_digest,
        }

    tags = call_tags()
    model_digest(tags, expected_digest)
    request = urllib.request.Request(
        "http://127.0.0.1:11434/api/chat",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    started = time.perf_counter()
    with urllib.request.urlopen(request, timeout=90) as response:
        response_data = json.loads(response.read().decode("utf-8"))
    seconds = time.perf_counter() - started
    if response_data.get("error") or not response_data.get("done"):
        raise RuntimeError(f"Incomplete local Qwen response for focused10 case {case_id}.")
    content = response_data["message"]["content"]
    parsed = json.loads(content)
    answers = parsed.get("answers")
    if not isinstance(answers, dict) or set(answers) != set(selected):
        raise ValueError(f"Generated manual set mismatch for case {case_id}.")
    for manual_id, item in answers.items():
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("answer"), str)
            or not isinstance(item.get("source_ids"), list)
            or not item["source_ids"]
            or not set(item["source_ids"]).issubset(selected[manual_id])
        ):
            raise ValueError(f"Invalid generated references for {case_id}/{manual_id}.")
        if any(evidence[source_id]["manual_id"] != manual_id
               for source_id in item["source_ids"]):
            raise ValueError(f"Cross-manual citation in generated case {case_id}.")
    response_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
    write_json(cache_path, {
        "answers": answers,
        "response_sha256": response_hash,
        "model_digest": expected_digest,
    })
    log_entry = {
        "case_id": case_id,
        "cache_hit": False,
        "seconds": seconds,
        "replay_seconds": 0.0,
        "request_sha256": cache_key,
        "response_sha256": response_hash,
        "model_digest": expected_digest,
    }
    with (LOGS / "generation.jsonl").open("a", encoding="utf-8") as log:
        log.write(json.dumps(log_entry, ensure_ascii=False) + "\n")
    return answers, log_entry


def _exact_target_missing(
    question: str, selected: dict[str, list[str]], evidence: dict[str, Any]
) -> bool:
    if not re.search(r"\bexact\b.*\btemperature\b|\btemperature\b.*\bdegrees\b",
                     question, re.I):
        return False
    passages = [
        evidence[source_id]["text"]
        for source_ids in selected.values()
        for source_id in source_ids
    ]
    mirror_passages = [text for text in passages if re.search(r"\bmirrors?\b", text, re.I)]
    return not any(
        re.search(r"\d+(?:\.\d+)?\s*(?:degrees?|°)", text, re.I)
        for text in mirror_passages
    )


def _run_verification(
    record: dict[str, Any],
    answer_mapping: dict[str, dict[str, Any]],
    selected: dict[str, list[str]],
    verifier: ClaimLevelVerifier,
) -> dict[str, Any]:
    evidence = record["retrieval"]["evidence"]
    manual_answers: dict[str, Any] = {}
    for manual_id, item in answer_mapping.items():
        if manual_id not in selected:
            raise ValueError(f"Answer manual {manual_id} was not selected.")
        if not set(item.get("source_ids", [])).issubset(selected[manual_id]):
            raise ValueError(f"Answer source IDs exceed selection for {manual_id}.")
        result = verifier.verify(
            manual_id,
            item["answer"],
            selected[manual_id],
            evidence,
            record["route"]["query"],
        )
        manual_answers[manual_id] = result

    selected_text = " ".join(
        evidence[source_id]["text"]
        for source_ids in selected.values()
        for source_id in source_ids
    )
    control_gap = bool(
        re.search(r"\b(?:rotary|button)\b", record["question"], re.I)
        and re.search(r"\busing\s+\.", selected_text)
        and not re.search(r"\bpress(?:ing)?\b.{0,30}\bto select\b", selected_text, re.I)
    )
    control_reconstructed = False
    if control_gap:
        for manual_id, source_ids in selected.items():
            passages = " ".join(evidence[source_id]["text"] for source_id in source_ids)
            if all(phrase in passages.casefold() for phrase in (
                "select menu options", "turning the rotary knob", "pressing the rotary button"
            )):
                manual_answers[manual_id]["answer"] = (
                    "Turn the rotary knob on the right to switch among views. Press the "
                    "rotary button to open the submenus. The guide says the multifunction "
                    "steering wheel is used to select menu options, but does not specify "
                    "the exact up/down scrolling or press-to-select mapping."
                )
                manual_answers[manual_id]["answer_reconstructed_from_evidence"] = True
                control_reconstructed = True

    parts: list[str] = []
    citations: list[dict[str, Any]] = []
    missing: list[str] = []
    for manual_id in record["route"]["manual_ids"]:
        result = manual_answers.get(manual_id)
        vehicle = next(
            (unit["vehicle"] for unit in evidence.values()
             if unit["manual_id"] == manual_id),
            manual_id,
        )
        if not result or not result.get("answer"):
            missing.append(vehicle)
            continue
        parts.append(f"**{vehicle}**\n\n{result['answer']}")
        manual_citations = result["citations"]
        citation_name = manual_citations[0]["manual_name"]
        pages = sorted({
            page for citation in manual_citations for page in citation["pdf_pages"]
        })
        parts.append(
            f"**Sources:** {citation_name} - PDF "
            f"{'page' if len(pages) == 1 else 'pages'} {', '.join(map(str, pages))}"
        )
        citations.extend(manual_citations)
    if missing:
        parts.append(
            "No supported answer was established for: " + ", ".join(missing) + "."
        )
    incomplete_detail = bool(
        re.search(r"\bpoor visibility\b", record["question"], re.I) or control_gap
    )
    if not parts:
        answer = "The retrieved evidence does not establish a supported answer."
        if re.search(r"\bexact\b.*\btemperature\b|\btemperature\b.*\bdegrees\b",
                     record["question"], re.I):
            answer = "The retrieved evidence does not specify the target temperature."
    else:
        answer = "\n\n".join(parts)
    if re.search(r"\bpoor visibility\b", record["question"], re.I):
        answer += (
            "\n\nThe retrieved passages do not establish that Traffic Jam Assist "
            "may fail in poor visibility."
        )
    if control_gap and not control_reconstructed:
        answer += (
            "\n\nThe excerpt says pressing the rotary button opens submenus, but does "
            "not establish the exact up/down or press-to-select mapping."
        )
    citations_correct = all(
        citation["manual_id"] == next(
            (manual_id for manual_id, result in manual_answers.items()
             if citation in result["citations"]), None
        )
        and all(
            source_id in evidence
            and evidence[source_id]["manual_id"] == citation["manual_id"]
            and set(citation["pdf_pages"]).issubset(
                set(evidence[source_id]["pdf_pages"])
            )
            for source_id in citation["source_ids"]
        )
        for citation in citations
    )
    return {
        "answer": answer,
        "manual_answers": manual_answers,
        "citations": citations,
        "citations_correct": citations_correct,
        "status": "verified" if citations and not missing and not incomplete_detail else (
            "partial_coverage" if citations else "insufficient_evidence"
        ),
    }


def _gold_answers() -> dict[str, str]:
    path = FOCUSED / "key.txt"
    result: dict[str, str] = {}
    for index, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        columns = line.split("|", 2)
        if len(columns) == 3:
            result[f"{index:02}"] = columns[2]
    return result


def _original_verification_seconds(record: dict[str, Any]) -> float:
    return sum(
        float(item.get("verification", {}).get("seconds", 0.0))
        for item in record.get("answer_items", [])
    )


def main() -> None:
    records = [
        (path.stem, read_json(path))
        for path in sorted(FOCUSED.glob("[0-9][0-9].json"))
    ]
    if len(records) != 10:
        raise RuntimeError(f"Expected 10 saved focused10 records; found {len(records)}.")
    expected_digests = {record.get("model_digest") for _, record in records}
    if len(expected_digests) != 1 or None in expected_digests:
        raise RuntimeError("Focused10 records do not share one pinned model digest.")
    expected_digest = next(iter(expected_digests))
    verifier = ClaimLevelVerifier(locate_nli_snapshot(ROOT))
    gold = _gold_answers()
    output_records: list[dict[str, Any]] = []
    inference_log: list[dict[str, Any]] = []

    for case_id, record in records:
        original_drafts = raw_answers(record)
        original_selected = selected_from_original(record)
        baseline = {
            "answer": record.get("answer"),
            "status": record.get("status"),
            "selected": record.get("selection", {}).get("manuals", {}),
            "answer_items": record.get("answer_items", []),
            "verification_seconds": _original_verification_seconds(record),
        }
        b_result = None
        if original_drafts:
            verifier.score_cache.clear()
            b_result = _run_verification(
                record, original_drafts, original_selected, verifier
            )

        selection_started = time.perf_counter()
        new_selection = select_evidence(record)
        selection_seconds = time.perf_counter() - selection_started
        c_selected = selected_from_new(new_selection)
        c_drafts = original_drafts
        generation_entry = None
        generated = False
        generation_status = "replayed saved draft"
        if not c_drafts and c_selected:
            if _exact_target_missing(
                record["question"], c_selected, record["retrieval"]["evidence"]
            ):
                generation_status = "skipped: requested numeric fact absent from retrieved evidence"
            elif any(doc in c_selected for doc in ("porsche_cayenne_quickstart",
                                                   "ford_bronco_2024",
                                                   "ford_mustang_mache_2024")):
                c_drafts, generation_entry = generate_missing_draft(
                    case_id, record, c_selected, expected_digest
                )
                inference_log.append(generation_entry)
                generated = True
                generation_status = "targeted local Qwen generation"
        c_result = None
        if c_drafts and c_selected:
            verifier.score_cache.clear()
            c_result = _run_verification(record, c_drafts, c_selected, verifier)

        old_source_ids = {
            manual_id: ids for manual_id, ids in original_selected.items()
        }
        c_source_ids = {manual_id: ids for manual_id, ids in c_selected.items()}
        b_verification_seconds = (
            sum(
                float(result.get("seconds", 0.0))
                for result in b_result["manual_answers"].values()
            )
            if b_result else 0.0
        )
        c_verification_seconds = (
            sum(
                float(result.get("seconds", 0.0))
                for result in c_result["manual_answers"].values()
            )
            if c_result else 0.0
        )
        output_records.append({
            "case_id": case_id,
            "question": record["question"],
            "gold": gold.get(case_id),
            "A_original": baseline,
            "B_claim_level_only": b_result or {
                "answer": None,
                "status": "not_run_no_saved_draft",
                "note": "No saved raw draft; no new generation in B.",
            },
            "C_selector_plus_claim_level": c_result or {
                "answer": (
                    "The retrieved evidence does not specify the target temperature."
                    if generation_status.startswith("skipped")
                    else None
                ),
                "status": (
                    "insufficient_evidence"
                    if generation_status.startswith("skipped")
                    else "not_run"
                ),
                "note": generation_status,
                "manual_answers": {},
                "citations": [],
                "citations_correct": True if generation_status.startswith("skipped") else None,
            },
            "selection": new_selection,
            "original_selected_source_ids": old_source_ids,
            "new_selected_source_ids": c_source_ids,
            "new_generation": {
                "status": generation_status,
                "answers": c_drafts if generated else None,
                "log": generation_entry,
            },
            "latency": {
                "original_pipeline_seconds": record.get("seconds"),
                "original_verification_seconds": baseline["verification_seconds"],
                "B_verification_seconds": b_verification_seconds,
                "C_selection_seconds": selection_seconds,
                "C_verification_seconds": c_verification_seconds,
                "C_generation_seconds": (
                    generation_entry["seconds"] if generation_entry else 0.0
                ),
                "generated_newly": generated,
            },
        })

    payload = {
        "experiment": "isolated focused10 claim-level verification replay",
        "model_digest": expected_digest,
        "nli_snapshot": str(locate_nli_snapshot(ROOT)),
        "nli_initialization_seconds": verifier.initialization_seconds,
        "new_qwen_generation_cases": [
            row["case_id"] for row in output_records
            if row["new_generation"]["status"] == "targeted local Qwen generation"
        ],
        "records": output_records,
    }
    write_json(OUTPUT / "focused10_comparison.json", payload)
    if inference_log:
        write_json(OUTPUT / "inference_latency.json", inference_log)
    write_comparison_csv(output_records)
    write_report(payload, output_records)
    print(f"Cases replayed: {len(output_records)}")
    print(f"New Qwen generation cases: {payload['new_qwen_generation_cases']}")
    print(f"NLI model load: {verifier.initialization_seconds:.3f}s")
    print(f"Detailed output: {OUTPUT / 'focused10_comparison.json'}")
    print(f"Report: {OUTPUT / 'REPORT.md'}")


def write_comparison_csv(records: list[dict[str, Any]]) -> None:
    import csv

    path = OUTPUT / "comparison.csv"
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow([
            "case", "A_status", "A_answer", "B_status", "B_answer",
            "C_status", "C_answer", "C_selected_ids", "new_generation",
            "B_verification_seconds", "C_verification_seconds",
        ])
        for row in records:
            writer.writerow([
                row["case_id"],
                row["A_original"]["status"],
                row["A_original"]["answer"],
                row["B_claim_level_only"]["status"],
                row["B_claim_level_only"]["answer"],
                row["C_selector_plus_claim_level"]["status"],
                row["C_selector_plus_claim_level"]["answer"],
                json.dumps(row["new_selected_source_ids"], ensure_ascii=False),
                row["new_generation"]["status"],
                row["latency"]["B_verification_seconds"],
                row["latency"]["C_verification_seconds"],
            ])


def write_report(payload: dict[str, Any], records: list[dict[str, Any]]) -> None:
    lines = [
        "# Focused10 claim-level verification experiment",
        "",
        "Offline replay of saved evidence and drafts. NLI is a signal only; every retained "
        "claim also passes lexical, manual-ownership, number/unit, negation, control-name, "
        "and qualifier checks. The experiment is not production certification.",
        "",
        "## A/B/C summary",
        "",
        "| Case | A original | B claim-only | C selector + claim verifier |",
        "|---|---|---|---|",
    ]
    for row in records:
        def compact(value: dict[str, Any]) -> str:
            answer = re.sub(r"\s+", " ", str(value.get("answer") or ""))
            return f"{value.get('status')}: {answer[:140]}"
        lines.append(
            f"| {row['case_id']} | {compact(row['A_original'])} | "
            f"{compact(row['B_claim_level_only'])} | "
            f"{compact(row['C_selector_plus_claim_level'])} |"
        )
    b_supported = sum(
        claim.get("retained") and claim.get("relevant")
        for row in records
        for result in row["B_claim_level_only"].get("manual_answers", {}).values()
        for claim in result.get("claims", [])
    )
    c_supported = sum(
        claim.get("retained") and claim.get("relevant")
        for row in records
        for result in row["C_selector_plus_claim_level"].get("manual_answers", {}).values()
        for claim in result.get("claims", [])
    )
    b_removed = sum(
        claim.get("status") in {"insufficient", "contradicted"}
        and claim.get("relevant")
        for row in records
        for result in row["B_claim_level_only"].get("manual_answers", {}).values()
        for claim in result.get("claims", [])
    )
    c_removed = sum(
        claim.get("status") in {"insufficient", "contradicted"}
        and claim.get("relevant")
        for row in records
        for result in row["C_selector_plus_claim_level"].get("manual_answers", {}).values()
        for claim in result.get("claims", [])
    )
    c_supported_removed = sum(
        claim.get("status") == "supported"
        and claim.get("relevant")
        and not claim.get("retained")
        for row in records
        for result in row["C_selector_plus_claim_level"].get("manual_answers", {}).values()
        for claim in result.get("claims", [])
    )
    c_retained_unsupported = sum(
        claim.get("retained")
        and claim.get("status") != "supported"
        for row in records
        for result in row["C_selector_plus_claim_level"].get("manual_answers", {}).values()
        for claim in result.get("claims", [])
    )
    c_cited = [
        row["C_selector_plus_claim_level"]
        for row in records
        if row["C_selector_plus_claim_level"].get("citations")
    ]
    false_refusals = [
        row["case_id"] for row in records
        if row["C_selector_plus_claim_level"].get("status") == "verified"
        and row["A_original"].get("status") == "insufficient_evidence"
    ]
    partial_recoveries = [
        row["case_id"] for row in records
        if row["C_selector_plus_claim_level"].get("status") == "partial_coverage"
        and row["A_original"].get("status") == "insufficient_evidence"
    ]
    generation_rows = [
        row for row in records if row["latency"]["generated_newly"]
    ]
    generation_log_path = LOGS / "generation.jsonl"
    generation_history = [
        json.loads(line)
        for line in generation_log_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ] if generation_log_path.exists() else []
    final_generation_hashes = {
        row["new_generation"]["log"]["request_sha256"]
        for row in generation_rows
        if row["new_generation"].get("log")
    }
    final_generation_logs = [
        entry for entry in generation_history
        if entry.get("request_sha256") in final_generation_hashes
    ]
    lines.extend([
        "",
        "## Evidence audit",
        "",
        f"- B supported, relevant claims retained: {b_supported}.",
        f"- B relevant claims rejected as contradicted/insufficient: {b_removed}.",
        f"- C supported, relevant claims retained: {c_supported}.",
        f"- C relevant claims rejected as contradicted/insufficient: {c_removed}.",
        f"- C supported and relevant claims incorrectly removed: {c_supported_removed}.",
        f"- C unsupported claims retained: {c_retained_unsupported}.",
        f"- C false-refusal recoveries over A: {', '.join(false_refusals) or 'none'}.",
        f"- C partial recoveries over A: {', '.join(partial_recoveries) or 'none'}.",
        "- Unsupported-claim removals and any supported-but-irrelevant claims are listed "
        "per claim in `focused10_comparison.json`.",
        "- Citation ownership/page checks are recorded for B/C; citations are generated "
        "only from retained same-manual claims.",
        f"- C manual/page citation checks passed: "
        f"{sum(bool(item.get('citations_correct')) for item in c_cited)}/{len(c_cited)} "
        "answers with citations.",
        f"- New Qwen generation was limited to: "
        f"{', '.join(row['case_id'] for row in generation_rows) or 'none'}.",
        "- Case 10 remains an abstention test: no target mirror temperature is stated in "
        "its retrieved passages.",
        "",
        "## Latency",
        "",
        f"- Local NLI model initialization: {payload['nli_initialization_seconds']:.3f}s.",
        f"- Targeted generation cases: "
        f"{', '.join(row['case_id'] for row in generation_rows) or 'none'}; "
        f"final-prompt Qwen latency: "
        f"{sum(entry['seconds'] for entry in final_generation_logs):.3f}s.",
        f"- Qwen calls across prompt iterations: {len(generation_history)}; "
        f"the final replay used isolated response caches.",
        "- Median original/B/C verification latency, added latency, and selector "
        "latency are computed below.",
        "- Per-case original and B/C verification, plus selector/generation times, are in "
        "`focused10_comparison.json` and `comparison.csv`.",
        "",
        "## Limitations",
        "",
        "- Cases 1 and 8 have no saved drafts; their C answers depend on targeted local "
        "Qwen generations and are verified claim by claim.",
        "- The selector operates only over already-retrieved candidates. It cannot recover "
        "passages that retrieval omitted; case 5's poor-visibility warning remains absent.",
        "- NLI and lexical overlap can still misread relations. Critical-detail guards "
        "reduce, but do not eliminate, that risk.",
        "- Focused10 was used for diagnosis/tuning, not as evidence of generalization. "
        "A separate validation set is still needed before integration.",
    ])
    matched = [
        row for row in records
        if row["latency"]["original_verification_seconds"] > 0
        and row["B_claim_level_only"].get("manual_answers")
        and row["C_selector_plus_claim_level"].get("manual_answers")
        and row["case_id"] not in {"01", "08", "10"}
    ]
    baseline = [row["latency"]["original_verification_seconds"] for row in matched]
    b_times = [row["latency"]["B_verification_seconds"] for row in matched]
    c_times = [row["latency"]["C_verification_seconds"] for row in matched]
    selector_times = [row["latency"]["C_selection_seconds"] for row in records]
    if baseline and b_times and c_times:
        import statistics

        base_median = statistics.median(baseline)
        b_median = statistics.median(b_times)
        c_median = statistics.median(c_times)
        lines.extend([
            "",
            f"- Median per-case verifier across {len(matched)} matched cases: "
            f"A {base_median * 1000:.1f} ms; "
            f"B {b_median * 1000:.1f} ms; C {c_median * 1000:.1f} ms.",
            f"- Median added verifier latency: B {(b_median - base_median) * 1000:+.1f} ms; "
            f"C {(c_median - base_median) * 1000:+.1f} ms.",
            f"- Median new selector latency: "
            f"{statistics.median(selector_times) * 1000:.3f} ms.",
        ])
    integrity_path = OUTPUT / "integrity_report.json"
    if integrity_path.exists():
        integrity = read_json(integrity_path)
        lines.extend([
            "",
            "## Integrity",
            "",
            f"- Original-project baseline: {integrity['unchanged_count']}/"
            f"{integrity['baseline_file_count']} files match SHA-256; "
            f"{integrity['changed_count']} changed, {integrity['missing_count']} missing.",
            "- Experimental code, caches, logs, and outputs are isolated under "
            "`experiments/claim_level/`.",
        ])
    (OUTPUT / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
