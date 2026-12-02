"""Run the frozen, one-pass local holdout and score against its frozen source key."""
import datetime as dt
import hashlib
import json
import statistics
from pathlib import Path

from environment import ROOT
from pipeline import MODEL_NAME, Pipeline


HOLDOUT = ROOT / "holdout"
KEY_PATH = HOLDOUT / "QUESTIONS_AND_ANSWER_KEY.json"
MANIFEST_PATH = HOLDOUT / "FREEZE_MANIFEST.json"
RESULTS_PATH = HOLDOUT / "VALIDATION_RESULTS.json"
REPORT_PATH = HOLDOUT / "VALIDATION_REPORT.md"
FROZEN_CODE_FILES = [
    "app.py",
    "environment.py",
    "ingest.py",
    "legacy_rules.py",
    "manuals.json",
    "original_ui_assets.py",
    "pipeline.py",
    "retrieval.py",
    "routing.py",
    "run_regression.py",
    "run_holdout.py",
    "tests/test_pipeline.py",
]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_frozen_inputs() -> tuple[dict, dict]:
    key = json.loads(KEY_PATH.read_text(encoding="utf-8"))
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    if sha256_file(KEY_PATH) != manifest["question_key_sha256"]:
        raise RuntimeError("Frozen holdout questions or answer key changed after hashing.")
    for relative, expected_hash in manifest["code_sha256"].items():
        if sha256_file(ROOT / relative) != expected_hash:
            raise RuntimeError(f"Frozen implementation file changed: {relative}")
    if key["source_corpus_sha256"] != manifest["corpus_sha256"]:
        raise RuntimeError("Holdout answer key and frozen corpus do not match.")
    return key, manifest


def score_case(case: dict, record: dict) -> dict:
    key = case["answer_key"]
    expected_units = [
        item["unit_id"] for item in key.get("source_passages", [])
        if item.get("unit_id")
    ]
    evidence = record.get("retrieval", {}).get("evidence", {})
    selected_ids = {
        source_id
        for source_ids in record.get("selected_source_ids", {}).values()
        for source_id in source_ids
    }
    selected_units = {
        evidence[source_id]["unit_id"]
        for source_id in selected_ids
        if source_id in evidence
    }
    expected_units_found = [
        unit_id for unit_id in expected_units if unit_id in selected_units
    ]
    manual_ids = set(case["manual_ids"])
    expected_pages = key.get("relevant_pdf_pages", [])
    page_map = expected_pages if isinstance(expected_pages, dict) else None
    citations = record.get("citations", [])
    citation_checks = []
    for citation in citations:
        allowed = (
            page_map.get(citation["manual_id"], [])
            if page_map is not None
            else expected_pages
        )
        citation_checks.append({
            "manual_matches_key": citation["manual_id"] in manual_ids,
            "pages_match_key": bool(set(citation["pdf_pages"]) & set(allowed)),
            "quote_is_verbatim": (
                citation["source_id"] in evidence
                and citation["verbatim_quote"]
                == evidence[citation["source_id"]]["text"].strip()
            ),
        })

    abstention = case.get("expected_abstention", False)
    correct_abstention = abstention and not citations and record["status"] == "insufficient_evidence"
    source_complete = bool(expected_units) and len(expected_units_found) == len(expected_units)
    answerable_success = (
        not abstention
        and source_complete
        and bool(citations)
        and all(check["manual_matches_key"] and check["pages_match_key"] and check["quote_is_verbatim"]
                for check in citation_checks)
    )
    if abstention:
        outcome = "correct_abstention" if correct_abstention else "abstention_failure"
    elif answerable_success:
        outcome = "source_complete"
    elif not citations:
        outcome = "false_refusal"
    elif expected_units and not expected_units_found:
        outcome = "expected_source_not_selected"
    else:
        outcome = "partial_or_citation_failure"

    if record.get("route", {}).get("manual_ids") != case["manual_ids"]:
        cause = "routing"
    elif any(unit_id not in selected_units for unit_id in expected_units):
        retrieved_units = {
            unit["unit_id"] for unit in evidence.values()
        }
        cause = (
            "retrieval" if any(unit_id not in retrieved_units for unit_id in expected_units)
            else "selection"
        )
    elif outcome not in ("source_complete", "correct_abstention"):
        cause = "citation_or_output"
    else:
        cause = None

    return {
        "id": case["id"],
        "category": case.get("category"),
        "question": case["question"],
        "expected_manual_ids": case["manual_ids"],
        "routed_manual_ids": record.get("route", {}).get("manual_ids", []),
        "expected_answer": key["expected_answer"],
        "answer": record["answer"],
        "status": record["status"],
        "outcome": outcome,
        "failure_cause": cause,
        "expected_source_units": expected_units,
        "selected_source_units": sorted(selected_units),
        "expected_source_units_found": expected_units_found,
        "citations": record.get("citations", []),
        "citation_checks": citation_checks,
        "latency_seconds": record.get("seconds"),
        "retrieval_seconds": record.get("retrieval", {}).get("seconds"),
        "verification_seconds": 0.0,
        "inference_calls": record.get("inference_calls", []),
        "inference_call_count": len(record.get("inference_calls", [])),
        "pipeline_record_sha256": hashlib.sha256(
            json.dumps(record, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest(),
    }


def write_report(result: dict) -> None:
    outcomes = result["outcome_counts"]
    median_latency = result.get("median_latency_seconds")
    lines = [
        "# Frozen Six-Question Holdout",
        "",
        "One pass of the frozen isolated implementation. The holdout key was checked before "
        "inference; no prompt, threshold, routing, or code changes were made during this run.",
        "",
        f"- Model: `{result['model']['name']}` (`{result['model']['digest']}`)",
        f"- Corpus SHA-256: `{result['corpus_sha256']}`",
        f"- Question-key SHA-256: `{result['question_key_sha256']}`",
        f"- Qwen inference calls: {result['inference_call_count']}",
        f"- Median end-to-end question latency: "
        f"{median_latency:.2f} s" if median_latency is not None else "- Median latency: n/a",
        "",
        "## Automated outcomes",
        "",
        "| Outcome | Count |",
        "|---|---:|",
    ]
    lines.extend(f"| {name.replace('_', ' ')} | {count} |" for name, count in outcomes.items())
    lines.extend([
        "",
        "Every answer is rendered as exact source text, not a generated paraphrase. "
        "Automated `source_complete` means the frozen key's cited unit(s) were selected, "
        "the manual/page references matched, and quoted text matched the indexed source. "
        "It is not a general semantic-accuracy score.",
        "",
        "## Cases",
        "",
    ])
    for case in result["cases"]:
        lines.extend([
            f"### {case['id']} — {case['outcome']}",
            "",
            f"- Question: {case['question']}",
            f"- Route: {', '.join(case['routed_manual_ids']) or 'none'}",
            f"- Latency: {case['latency_seconds']:.2f} s; "
            f"model calls: {case['inference_call_count']}",
            f"- Failure cause: {case['failure_cause'] or 'none'}",
            f"- Answer: {case['answer'].replace(chr(10), ' ')}",
            "",
        ])
    lines.extend([
        "## Interpretation",
        "",
        "This small holdout is a smoke-level check, not proof of generalization. "
        "Compare its results with the saved unseen10 diagnostic only as separate tests; "
        "the original system was not rerun on this new holdout.",
        "",
    ])
    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    key, manifest = load_frozen_inputs()
    pipeline = Pipeline()
    if pipeline.corpus["corpus_sha256"] != manifest["corpus_sha256"]:
        raise RuntimeError("Runtime corpus differs from the frozen holdout corpus.")
    if pipeline.model_record["digest"] != manifest["model"]["digest"]:
        raise RuntimeError("Runtime Qwen digest differs from the frozen holdout model.")
    if sha256_file(KEY_PATH) != manifest["question_key_sha256"]:
        raise RuntimeError("Holdout key changed immediately before evaluation.")

    existing = {}
    if RESULTS_PATH.is_file():
        saved = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
        if saved.get("question_key_sha256") != manifest["question_key_sha256"]:
            raise RuntimeError("Existing holdout results belong to a different question key.")
        existing = {case["id"]: case for case in saved.get("cases", [])}

    cases_by_id = {case["id"]: case for case in key["questions"]}
    results = [existing[case_id] for case_id in cases_by_id if case_id in existing]
    for case_id, case in cases_by_id.items():
        if case_id in existing:
            continue
        record = pipeline.ask(case["question"], persist=False)
        scored = score_case(case, record)
        results.append(scored)
        partial = {
            "holdout_id": key["holdout_id"],
            "question_key_sha256": manifest["question_key_sha256"],
            "corpus_sha256": manifest["corpus_sha256"],
            "model": manifest["model"],
            "cases": results,
        }
        RESULTS_PATH.write_text(
            json.dumps(partial, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    ordered = [next(case for case in results if case["id"] == case_id) for case_id in cases_by_id]
    outcome_counts = {}
    for case in ordered:
        outcome_counts[case["outcome"]] = outcome_counts.get(case["outcome"], 0) + 1
    latencies = [case["latency_seconds"] for case in ordered if case["latency_seconds"] is not None]
    final = {
        "holdout_id": key["holdout_id"],
        "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "question_key_sha256": manifest["question_key_sha256"],
        "freeze_manifest_sha256": sha256_file(MANIFEST_PATH),
        "implementation_sha256": manifest["implementation_sha256"],
        "corpus_sha256": manifest["corpus_sha256"],
        "model": manifest["model"],
        "configuration": manifest["configuration"],
        "question_count": len(ordered),
        "inference_call_count": sum(case["inference_call_count"] for case in ordered),
        "median_latency_seconds": statistics.median(latencies) if latencies else None,
        "outcome_counts": outcome_counts,
        "cases": ordered,
    }
    RESULTS_PATH.write_text(json.dumps(final, ensure_ascii=False, indent=2), encoding="utf-8")
    write_report(final)
    print(json.dumps({key: value for key, value in final.items() if key != "cases"}, indent=2))
    for case in ordered:
        print(
            case["id"], case["outcome"], "cause=" + str(case["failure_cause"]),
            "latency=" + str(round(case["latency_seconds"] or 0, 2)),
            "calls=" + str(case["inference_call_count"]),
        )


if __name__ == "__main__":
    main()
