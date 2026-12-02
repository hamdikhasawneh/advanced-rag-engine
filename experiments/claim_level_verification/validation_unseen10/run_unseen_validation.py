"""Freeze and run one isolated A/B/C validation pass on unseen manual questions."""
from __future__ import annotations

import argparse
import ast
import copy
import datetime as dt
import gc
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
CLAIM_LEVEL = HERE.parent
PROJECT = HERE.parents[2]
DESKTOP = PROJECT.parents[1]
QUESTION_FILE = HERE / "QUESTIONS_AND_ANSWER_KEY.json"
FREEZE_FILE = HERE / "FREEZE_MANIFEST.json"
INTEGRITY_FILE = HERE / "INTEGRITY_REPORT.json"
RESULTS_FILE = HERE / "VALIDATION_RESULTS.json"
LOG_DIR = HERE / "logs"
CACHE_DIR = HERE / "cache"
TEMP_DIR = HERE / "tmp"
BASELINE_FILE = CLAIM_LEVEL / "integrity_baseline.json"
CORPUS_FILE = PROJECT / "results" / "ingestion-20261123T100408Z.json"

sys.dont_write_bytecode = True
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

PROTECTED_PROJECT_FILES = (
    "alignment.py",
    "app.py",
    "environment.py",
    "ingest.py",
    "legacy_rules.py",
    "manuals.json",
    "pipeline.py",
    "retrieval.py",
    "routing.py",
    "verification.py",
)
PROTECTED_EXPERIMENT_FILES = (
    "README.md",
    "claim_verification.py",
    "selector.py",
    "run_replay.py",
    "test_claim_level.py",
    "outputs/REPORT.md",
    "outputs/focused10_comparison.json",
    "outputs/comparison.csv",
    "outputs/integrity_report.json",
    "outputs/inference_latency.json",
    "logs/generation.jsonl",
)
SOURCE_PDF_NAMES = (
    "BMW Manual.pdf",
    "Ford Bronco Manual.pdf",
    "Land Cruiser Manual.pdf",
    "Mustang Manual.pdf",
    "Porshe Manual.pdf",
)
EXPERIMENT_FILES = (
    "experiments/claim_level/claim_verification.py",
    "experiments/claim_level/selector.py",
    "experiments/claim_level/run_replay.py",
    "experiments/claim_level/test_claim_level.py",
)
PIPELINE_FILES = (
    "pipeline.py",
    "retrieval.py",
    "routing.py",
    "verification.py",
    "legacy_rules.py",
    "alignment.py",
    "ingest.py",
    "environment.py",
    "manuals.json",
)


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def normalized_question(value: str) -> str:
    value = value.casefold()
    value = re.sub(r"[^\w\s]", " ", value, flags=re.UNICODE)
    return " ".join(value.split())


def _extract_known_questions(value: Any, found: set[str]) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            if (
                key.casefold() in {"question", "query"}
                and isinstance(child, str)
                and len(child.strip()) > 12
            ):
                found.add(" ".join(child.split()))
            _extract_known_questions(child, found)
    elif isinstance(value, list):
        for child in value:
            _extract_known_questions(child, found)


def known_questions() -> set[str]:
    found: set[str] = set()
    reports = PROJECT / "reports"
    for path in reports.rglob("*.json"):
        if path.name in {"preservation_baseline.json", "integrity_baseline.json"}:
            continue
        try:
            _extract_known_questions(
                json.loads(path.read_text(encoding="utf-8-sig")), found
            )
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
    for path in (PROJECT / "results").glob("question-*.json"):
        _extract_known_questions(
            json.loads(path.read_text(encoding="utf-8-sig")), found
        )
    for name in ("focused10", "holdout20"):
        key_path = reports / name / "key.txt"
        for line in key_path.read_text(encoding="utf-8-sig").splitlines():
            if "|" in line:
                found.add(" ".join(line.split("|", 1)[0].split()))
    return found


def integrity_snapshot() -> dict[str, Any]:
    baseline = read_json(BASELINE_FILE)
    entries = []
    for item in baseline["files"]:
        path = PROJECT / item["path"]
        if not path.is_file():
            entries.append({
                "path": item["path"],
                "baseline_sha256": item["sha256"],
                "current_sha256": None,
                "status": "missing",
            })
            continue
        actual = sha256_file(path)
        entries.append({
            "path": item["path"],
            "baseline_sha256": item["sha256"],
            "current_sha256": actual,
            "status": (
                "unchanged"
                if actual.casefold() == item["sha256"].casefold()
                else "changed"
            ),
        })
    return {
        "baseline_file_count": baseline["file_count"],
        "checked_count": len(entries),
        "unchanged_count": sum(row["status"] == "unchanged" for row in entries),
        "changed_count": sum(row["status"] == "changed" for row in entries),
        "missing_count": sum(row["status"] == "missing" for row in entries),
        "all_match": all(row["status"] == "unchanged" for row in entries),
        "files": entries,
    }


def protected_hashes(
    project_paths: tuple[str, ...] = PROTECTED_PROJECT_FILES,
    experiment_paths: tuple[str, ...] = PROTECTED_EXPERIMENT_FILES,
) -> dict[str, Any]:
    return {
        "project": {
            name: sha256_file(PROJECT / name) for name in project_paths
        },
        "existing_claim_level": {
            name: sha256_file(CLAIM_LEVEL / name)
            for name in experiment_paths
            if (CLAIM_LEVEL / name).is_file()
        },
    }


def source_pdf_hashes() -> dict[str, str]:
    return {
        name: sha256_file(DESKTOP / name)
        for name in SOURCE_PDF_NAMES
    }


def latest_corpus() -> dict[str, Any]:
    if not CORPUS_FILE.is_file():
        raise FileNotFoundError(f"Frozen ingestion corpus is missing: {CORPUS_FILE}")
    return read_json(CORPUS_FILE)


def source_preflight(
    questions: dict[str, Any],
    corpus: dict[str, Any],
    known: set[str],
) -> dict[str, Any]:
    rows = questions["questions"]
    if len(rows) != 10:
        raise ValueError(f"Expected exactly 10 questions; found {len(rows)}.")
    if len({row["id"] for row in rows}) != 10:
        raise ValueError("Question IDs must be unique.")
    expected_counts = questions["selection_policy"]["category_counts"]
    expected_known = questions["selection_policy"]["known_prior_question_texts_checked"]
    if len(known) != expected_known:
        raise ValueError(
            f"Known-question inventory changed: expected {expected_known}, found {len(known)}."
        )
    actual_counts: dict[str, int] = {}
    for row in rows:
        actual_counts[row["category"]] = actual_counts.get(row["category"], 0) + 1
    if actual_counts != expected_counts:
        raise ValueError(f"Question category mismatch: {actual_counts}")

    known_normalized = {normalized_question(item) for item in known}
    duplicates = [
        row["id"] for row in rows
        if normalized_question(row["question"]) in known_normalized
    ]
    if duplicates:
        raise ValueError(f"Question text repeats a known case: {duplicates}")
    if len({normalized_question(row["question"]) for row in rows}) != 10:
        raise ValueError("Two validation questions normalize to the same text.")

    units = {unit["unit_id"]: unit for unit in corpus["units"]}
    source_refs = []
    for row in rows:
        for source in row["answer_key"].get("source_passages", []):
            unit = units.get(source["unit_id"])
            if unit is None:
                raise ValueError(
                    f"{row['id']} references absent source unit {source['unit_id']}."
                )
            if unit["manual_id"] != source["manual_id"]:
                raise ValueError(
                    f"{row['id']} source ownership mismatch: {source['unit_id']}."
                )
            if not set(source["pdf_pages"]).issubset(set(unit["pdf_pages"])):
                raise ValueError(
                    f"{row['id']} source page mismatch: {source['unit_id']}."
                )
            source_refs.append(source["unit_id"])

    if questions["source_corpus"]["sha256"] != corpus["corpus_sha256"]:
        raise ValueError("The frozen source corpus hash does not match the key.")
    if len(source_pdf_hashes()) != len(SOURCE_PDF_NAMES):
        raise ValueError("One or more source PDFs are missing.")
    expected_pdf_hashes = {
        source["file"]: source["source_pdf_sha256"]
        for row in rows
        for source in row["answer_key"].get("source_passages", [])
    }
    for filename, expected in expected_pdf_hashes.items():
        if sha256_file(DESKTOP / filename) != expected:
            raise ValueError(f"Source PDF changed since question selection: {filename}")

    # Validate routing only; this does not call selection, generation, or a model.
    sys.path.insert(0, str(PROJECT))
    from routing import resolve

    manuals = read_json(PROJECT / "manuals.json")
    route_checks = []
    for row in rows:
        route = resolve(row["question"], [], manuals)
        matched = route["manual_ids"] == row["manual_ids"]
        route_checks.append({
            "id": row["id"],
            "resolved_manual_ids": route["manual_ids"],
            "expected_manual_ids": row["manual_ids"],
            "matched": matched,
        })
        if not matched:
            raise ValueError(
                f"{row['id']} does not resolve to the frozen manual scope: "
                f"{route['manual_ids']}"
            )
    return {
        "question_count": len(rows),
        "category_counts": actual_counts,
        "known_question_count": len(known),
        "duplicate_question_ids": duplicates,
        "source_unit_count": len(set(source_refs)),
        "source_unit_ids": sorted(set(source_refs)),
        "route_checks": route_checks,
    }


def _read_pipeline_prompts() -> dict[str, str]:
    tree = ast.parse((PROJECT / "pipeline.py").read_text(encoding="utf-8"))
    values: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id in {
                    "SELECT_PROMPT", "GENERATE_PROMPT", "VERSION",
                }:
                    value = ast.literal_eval(node.value)
                    if isinstance(value, str):
                        values[target.id] = value
    if not {"SELECT_PROMPT", "GENERATE_PROMPT", "VERSION"}.issubset(values):
        raise ValueError("Could not read the pinned prompt/version constants.")
    return values


def local_qwen_record() -> dict[str, Any]:
    request = urllib.request.Request(
        "http://127.0.0.1:11434/api/tags",
        headers={"Accept": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=5) as response:
        data = json.loads(response.read().decode("utf-8"))
    model = next(
        (item for item in data.get("models", [])
         if item.get("name") == "qwen2.5:3b"),
        None,
    )
    if model is None:
        raise RuntimeError("The already-installed qwen2.5:3b model is unavailable.")
    return {"name": model["name"], "digest": model["digest"]}


def model_snapshot_record() -> dict[str, Any]:
    base = (
        PROJECT.parent
        / "granite_experiment"
        / "granite_rag_baseline"
        / "cache"
        / "huggingface"
        / "hub"
    )
    names = (
        "models--sentence-transformers--all-MiniLM-L6-v2",
        "models--cross-encoder--ms-marco-MiniLM-L-6-v2",
        "models--cross-encoder--nli-MiniLM2-L6-H768",
    )
    models = {}
    for name in names:
        snapshots = sorted((base / name / "snapshots").iterdir())
        if len(snapshots) != 1:
            raise RuntimeError(f"Expected one local model snapshot for {name}.")
        snapshot = snapshots[0]
        config = snapshot / "config.json"
        if not config.is_file():
            raise FileNotFoundError(f"Missing local model config: {config}")
        models[name] = {
            "snapshot_id": snapshot.name,
            "config_sha256": sha256_file(config),
            "config": read_json(config),
        }
    return models


def create_freeze() -> None:
    for path in (LOG_DIR, CACHE_DIR, TEMP_DIR, CACHE_DIR / "huggingface",
                 CACHE_DIR / "torch", CACHE_DIR / "xdg"):
        path.mkdir(parents=True, exist_ok=True)
    questions = read_json(QUESTION_FILE)
    corpus = latest_corpus()
    known = known_questions()
    preflight = source_preflight(questions, corpus, known)
    project_before = integrity_snapshot()
    if not project_before["all_match"]:
        raise RuntimeError("Original-project integrity failed before evaluation.")

    prompts = _read_pipeline_prompts()
    code_paths = list(dict.fromkeys(
        list(PIPELINE_FILES)
        + list(EXPERIMENT_FILES)
        + ["experiments/claim_level/README.md"]
    ))
    code_hashes = {path: sha256_file(PROJECT / path) for path in code_paths}
    existing_hashes = protected_hashes()
    pdf_hashes = source_pdf_hashes()
    qwen = local_qwen_record()
    snapshots = model_snapshot_record()
    question_sha = sha256_file(QUESTION_FILE)
    known_sha = sha256_bytes(
        "\n".join(sorted(normalized_question(q) for q in known)).encode("utf-8")
    )

    integrity = {
        "algorithm": "SHA-256",
        "baseline_manifest": str(BASELINE_FILE.relative_to(PROJECT)),
        "before": {
            "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
            **project_before,
        },
        "protected_existing_experiment_before": existing_hashes,
        "source_pdfs_before": pdf_hashes,
        "after": None,
        "status": "pre-run integrity verified; post-run check pending",
    }
    write_json(INTEGRITY_FILE, integrity)

    manifest = {
        "validation_id": "claim-level-unseen10",
        "frozen_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "evaluation_started": False,
        "question_file": QUESTION_FILE.name,
        "question_file_sha256": question_sha,
        "known_question_inventory_sha256": known_sha,
        "preflight": preflight,
        "source_corpus": {
            "file": str(CORPUS_FILE.relative_to(PROJECT)),
            "sha256": corpus["corpus_sha256"],
            "ingestion_version": corpus["version"],
        },
        "source_pdf_hashes": pdf_hashes,
        "implementation_hashes_sha256": code_hashes,
        "protected_existing_claim_level_hashes": existing_hashes,
        "model_configuration": {
            "qwen": qwen,
            "ollama_endpoint": "http://127.0.0.1:11434",
            "options": {
                "temperature": 0,
                "num_ctx": 4096,
                "num_thread": 6,
                "num_batch": 128,
                "num_predict_selection": 640,
                "num_predict_generation": 900,
                "stream": False,
                "keep_alive": "2h",
                "format": "structured JSON schema",
                "timeout_connect_seconds": 5,
                "timeout_read_seconds": 90,
            },
            "retrieval_models": snapshots,
            "nli_device": "cpu",
            "download_policy": "offline/local files only; no installation or download",
        },
        "frozen_pipeline": {
            "original_pipeline_version": prompts["VERSION"],
            "selection_prompt_sha256": sha256_bytes(
                prompts["SELECT_PROMPT"].encode("utf-8")
            ),
            "generation_prompt_sha256": sha256_bytes(
                prompts["GENERATE_PROMPT"].encode("utf-8")
            ),
            "original_verification": {
                "file": "verification.py",
                "behavior": (
                    "Whole-draft acceptance/rejection. Rejects a draft on unsupported "
                    "numbers, measurements/units, acronyms, wrong-manual references, "
                    "or image-dependent controls; then applies same-manual NLI and "
                    "legacy rules, returning no answer when no grounded answer remains."
                ),
            },
            "claim_level_verifier": {
                "file": "experiments/claim_level/claim_verification.py",
                "candidate_lexical_floor": 0.18,
                "max_source_candidates_per_claim": 8,
                "contradiction_probability_threshold": 0.65,
                "entailment_probability_threshold": 0.55,
                "entailment_lexical_coverage_threshold": 0.35,
                "strong_phrase_match_threshold": 0.72,
                "proximity_match_lexical_threshold": 0.45,
                "uses_nli_score_alone_as_proof": False,
                "critical_guards": [
                    "manual ownership",
                    "numbers and units",
                    "negation",
                    "control names",
                    "conditions and qualifiers",
                    "equipment applicability",
                    "question relevance",
                ],
                "freeze_note": "Entire verifier file SHA-256 also frozen; no post-selection rule or threshold changes.",
            },
            "experimental_selector": {
                "file": "experiments/claim_level/selector.py",
                "passage_coverage_threshold": 0.30,
                "section_match_alternative_threshold": 2,
                "maximum_selected_passages_per_manual": 4,
                "manual_scope_source": "original route",
                "freeze_note": "Entire selector file SHA-256 frozen; deterministic selector, no Qwen selection call.",
            },
            "retrieval": {
                "single_manual_candidates": 12,
                "comparison_candidates_per_manual": 4,
                "single_manual_max_evidence_units": 5,
                "comparison_max_evidence_units": 10,
                "ranking": "shared MiniLM/BM25 reciprocal rank fusion followed by document-aware cross-encoder reranking",
                "all_variants_share_same_retrieval_record": True,
            },
            "ab_specificity": {
                "A": "Original Pipeline.ask selection, generation, and verification.",
                "B": "Original A selector and exact original A drafts; only the frozen claim-level verifier is substituted.",
                "C": "Frozen experimental selector and verifier. Reuses an A draft when its cited source IDs remain selected; generates only for newly selected manuals or when an A draft cannot be used with C's selection. Same original generation prompt and model settings.",
            },
            "focused10_postprocessing": (
                "No selected question triggers run_replay.py's focused10-only "
                "rotary-control, poor-visibility, target-temperature, or tailgate "
                "recovery branches."
            ),
        },
    }
    write_json(FREEZE_FILE, manifest)
    print("Freeze created; no Qwen chat/inference call was made.")
    print(f"Questions: {preflight['question_count']}; categories: {preflight['category_counts']}")
    print(f"Known question texts checked: {preflight['known_question_count']}")
    print(f"Original project hashes: {project_before['unchanged_count']}/{project_before['baseline_file_count']} match.")
    print(f"Frozen question SHA-256: {question_sha}")


def verify_frozen() -> tuple[dict[str, Any], dict[str, Any]]:
    manifest = read_json(FREEZE_FILE)
    if manifest.get("evaluation_started"):
        raise RuntimeError("A validation pass is already marked as started.")
    if sha256_file(QUESTION_FILE) != manifest["question_file_sha256"]:
        raise RuntimeError("The frozen question/key file changed after freeze.")
    for name, expected in manifest["implementation_hashes_sha256"].items():
        if sha256_file(PROJECT / name) != expected:
            raise RuntimeError(f"Frozen implementation file changed: {name}")
    now_hashes = protected_hashes()
    if now_hashes != manifest["protected_existing_claim_level_hashes"]:
        raise RuntimeError("Protected prior experiment code/results changed after freeze.")
    if source_pdf_hashes() != manifest["source_pdf_hashes"]:
        raise RuntimeError("A source PDF changed after the answer key was frozen.")
    pre = integrity_snapshot()
    if not pre["all_match"]:
        raise RuntimeError("Original-project SHA-256 check failed before inference.")
    corpus = latest_corpus()
    if corpus["corpus_sha256"] != manifest["source_corpus"]["sha256"]:
        raise RuntimeError("Source corpus changed after freeze.")
    qwen = local_qwen_record()
    if qwen != manifest["model_configuration"]["qwen"]:
        raise RuntimeError("Local Qwen model tag/digest changed after freeze.")
    return manifest, pre


def _original_selected(record: dict[str, Any]) -> dict[str, list[str]]:
    selected = {}
    for manual_id, item in record.get("selection", {}).get("manuals", {}).items():
        if item.get("supported") and item.get("source_ids"):
            selected[manual_id] = list(item["source_ids"])
    return selected


def _experimental_selected(selection: dict[str, Any]) -> dict[str, list[str]]:
    return {
        manual_id: list(item["source_ids"])
        for manual_id, item in selection.get("manuals", {}).items()
        if item.get("supported") and item.get("source_ids")
    }


def _answer_schema(selected: dict[str, list[str]]) -> dict[str, Any]:
    entries = {
        manual_id: {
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
        for manual_id, source_ids in selected.items()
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


def _generate_for_selection(
    pipe: Any,
    record: dict[str, Any],
    selected: dict[str, list[str]],
    manuals: set[str],
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    from pipeline import GENERATE_PROMPT

    evidence = record["retrieval"]["evidence"]
    target = {manual: selected[manual] for manual in selected if manual in manuals}
    if not target:
        return {}, []
    facts = "\n\n".join(
        f"[{source_id}] manual_id={evidence[source_id]['manual_id']}; "
        f"{evidence[source_id]['section']}\n{evidence[source_id]['text']}"
        for source_ids in target.values()
        for source_id in source_ids
    )
    user = "QUESTION: " + record["route"]["query"] + "\nMANUAL FACTS:\n" + facts
    call_record: dict[str, Any] = {"inference_calls": []}
    response = pipe.call(
        "generation", GENERATE_PROMPT, user, _answer_schema(target), call_record
    )
    answers = response.get("answers")
    if not isinstance(answers, dict) or set(answers) != set(target):
        raise ValueError("C generation returned a different manual set.")
    for manual_id, item in answers.items():
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("answer"), str)
            or not isinstance(item.get("source_ids"), list)
            or not item["source_ids"]
            or not set(item["source_ids"]).issubset(target[manual_id])
        ):
            raise ValueError(f"Invalid C generation references for {manual_id}.")
        if any(evidence[source_id]["manual_id"] != manual_id
               for source_id in item["source_ids"]):
            raise ValueError(f"C generation cited a different manual for {manual_id}.")
    return answers, call_record["inference_calls"]


def _compose_variant(
    route_manual_ids: list[str],
    evidence: dict[str, Any],
    manuals: list[dict[str, Any]],
    manual_answers: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    parts = []
    citations = []
    missing = []
    for manual_id in route_manual_ids:
        result = manual_answers.get(manual_id)
        if not result or not result.get("answer"):
            manual = next(
                (item for item in manuals if item["manual_id"] == manual_id), None
            )
            missing.append(manual["vehicle"] if manual else manual_id)
            continue
        manual = next(
            (item for item in manuals if item["manual_id"] == manual_id), None
        )
        vehicle = manual["vehicle"] if manual else manual_id
        parts.append(f"**{vehicle}**\n\n{result['answer']}")
        refs = result.get("citations", [])
        if refs:
            name = refs[0]["manual_name"]
            pages = sorted({
                page for ref in refs for page in ref.get("pdf_pages", [])
            })
            parts.append(
                f"**Sources:** {name} - PDF "
                f"{'page' if len(pages) == 1 else 'pages'} "
                f"{', '.join(map(str, pages))}"
            )
            citations.extend(refs)
    if missing:
        parts.append(
            "No supported answer was established for: " + ", ".join(missing) + "."
        )
    if not parts:
        answer = "The selected evidence does not establish a supported answer."
        status = "insufficient_evidence"
    else:
        answer = "\n\n".join(parts)
        status = "partial_coverage" if missing else "verified"

    citation_checks = []
    for citation in citations:
        source_ids = citation.get("source_ids", [])
        valid = bool(source_ids) and all(
            source_id in evidence
            and evidence[source_id]["manual_id"] == citation["manual_id"]
            and set(citation.get("pdf_pages", [])).issubset(
                set(evidence[source_id].get("pdf_pages", []))
            )
            for source_id in source_ids
        )
        citation_checks.append({
            "citation": citation,
            "correct": valid,
        })
    return {
        "answer": answer,
        "status": status,
        "manual_answers": manual_answers,
        "citations": citations,
        "citation_checks": citation_checks,
        "citations_correct": all(row["correct"] for row in citation_checks),
    }


def _verify_drafts(
    verifier: Any,
    record: dict[str, Any],
    selected: dict[str, list[str]],
    drafts: dict[str, dict[str, Any]],
) -> tuple[dict[str, Any], float]:
    started = time.perf_counter()
    evidence = record.get("retrieval", {}).get("evidence", {})
    manual_answers = {}
    for manual_id, item in drafts.items():
        if manual_id not in selected:
            continue
        result = verifier.verify(
            manual_id,
            item["answer"],
            selected[manual_id],
            evidence,
            record["route"]["query"],
        )
        manual_answers[manual_id] = result
    result = _compose_variant(
        record["route"]["manual_ids"],
        evidence,
        record.get("_manual_registry", []),
        manual_answers,
    )
    return result, time.perf_counter() - started


def _summarize_calls(calls: list[dict[str, Any]]) -> list[dict[str, Any]]:
    summaries = []
    for call in calls:
        request = call.get("request", {})
        response = call.get("response", {})
        messages = request.get("messages", [])
        message_digest = sha256_bytes(json.dumps(
            messages, ensure_ascii=False, sort_keys=True
        ).encode("utf-8"))
        schema_digest = sha256_bytes(json.dumps(
            request.get("format", {}), ensure_ascii=False, sort_keys=True
        ).encode("utf-8"))
        content = response.get("message", {}).get("content", "")
        summaries.append({
            "stage": call.get("stage"),
            "seconds": float(call.get("seconds", 0.0)),
            "request_model": request.get("model"),
            "options": request.get("options"),
            "messages_sha256": message_digest,
            "schema_sha256": schema_digest,
            "response_sha256": sha256_bytes(content.encode("utf-8")),
            "prompt_eval_count": response.get("prompt_eval_count"),
            "eval_count": response.get("eval_count"),
            "done_reason": response.get("done_reason"),
        })
    return summaries


def _a_verification_seconds(record: dict[str, Any]) -> float:
    return sum(
        float(item.get("verification", {}).get("seconds", 0.0))
        for item in record.get("answer_items", [])
    )


def _stage_seconds(record: dict[str, Any], stage: str) -> float:
    return sum(
        float(call.get("seconds", 0.0))
        for call in record.get("inference_calls", [])
        if call.get("stage") == stage
    )


def _sanitize_original_record(record: dict[str, Any]) -> dict[str, Any]:
    clean = copy.deepcopy(record)
    clean["inference_calls"] = _summarize_calls(record.get("inference_calls", []))
    clean.pop("record_path", None)
    return clean


def run_evaluation() -> None:
    manifest, pre_integrity = verify_frozen()
    manifest["evaluation_started"] = True
    manifest["evaluation_started_utc"] = dt.datetime.now(dt.timezone.utc).isoformat()
    write_json(FREEZE_FILE, manifest)
    questions = read_json(QUESTION_FILE)
    records = questions["questions"]
    if len(records) != 10:
        raise ValueError("A validation pass must contain exactly 10 questions.")
    for directory in (
        CACHE_DIR, CACHE_DIR / "huggingface", CACHE_DIR / "torch",
        CACHE_DIR / "xdg", TEMP_DIR, LOG_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)

    # Import the original pipeline first, then redirect only its vector/cache paths.
    sys.path.insert(0, str(PROJECT))
    sys.path.insert(0, str(CLAIM_LEVEL))
    import pipeline as original_pipeline
    import retrieval as original_retrieval

    cache_env = {
        "HF_HOME": CACHE_DIR / "huggingface",
        "HF_HUB_CACHE": CACHE_DIR / "huggingface" / "hub",
        "TORCH_HOME": CACHE_DIR / "torch",
        "XDG_CACHE_HOME": CACHE_DIR / "xdg",
        "TEMP": TEMP_DIR,
        "TMP": TEMP_DIR,
        "TMPDIR": TEMP_DIR,
    }
    for key, path in cache_env.items():
        path.mkdir(parents=True, exist_ok=True)
        os.environ[key] = str(path)
    os.environ.update(
        HF_HUB_OFFLINE="1",
        TRANSFORMERS_OFFLINE="1",
        HF_HUB_DISABLE_TELEMETRY="1",
        PYTHONDONTWRITEBYTECODE="1",
    )
    original_retrieval.ROOT = HERE

    initialization_started = time.perf_counter()
    pipe = original_pipeline.Pipeline()
    pipeline_initialization_seconds = time.perf_counter() - initialization_started
    if pipe.model_record["digest"] != manifest["model_configuration"]["qwen"]["digest"]:
        raise RuntimeError("Pipeline loaded a Qwen digest different from the frozen digest.")
    if pipe.corpus["corpus_sha256"] != manifest["source_corpus"]["sha256"]:
        raise RuntimeError("Pipeline loaded a corpus different from the frozen corpus.")

    manual_registry = pipe.manuals
    original_records = []
    for item in records:
        started = time.perf_counter()
        record = pipe.ask(item["question"], history=[], persist=False)
        wall_seconds = time.perf_counter() - started
        if record.get("cache_hit"):
            raise RuntimeError(
                f"{item['id']} unexpectedly reused an in-memory answer; "
                "questions must receive one original A pass each."
            )
        record["_manual_registry"] = manual_registry
        original_records.append({
            "question": item,
            "record": record,
            "wall_seconds": wall_seconds,
        })
        print(
            f"A {item['id']}: status={record.get('status')} "
            f"calls={len(record.get('inference_calls', []))} "
            f"seconds={wall_seconds:.2f}"
        )

    # A has completed. Release its verifier and retrieval models before loading the
    # frozen experimental verifier; no A result is re-run.
    import legacy_rules

    legacy_rules.nli_model = None
    legacy_rules.nli_tokenizer = None
    pipe.verifier = None
    pipe.index = None
    gc.collect()

    from claim_verification import ClaimLevelVerifier, locate_nli_snapshot
    from selector import select_evidence

    verifier = ClaimLevelVerifier(locate_nli_snapshot(PROJECT))
    cases = []
    c_generation_calls = []
    for item, original in zip(records, original_records):
        record = original["record"]
        evidence = record.get("retrieval", {}).get("evidence", {})
        original_selected = _original_selected(record)
        raw_answers = (
            record.get("raw_generation", {}).get("answers", {})
            if isinstance(record.get("raw_generation"), dict)
            else {}
        )
        a_answers = {
            manual_id: {
                "answer": answer.get("answer"),
                "source_ids": answer.get("source_ids", []),
            }
            for manual_id, answer in raw_answers.items()
        }

        b_result = None
        b_wall = 0.0
        if a_answers:
            verifier.score_cache.clear()
            b_result, b_wall = _verify_drafts(
                verifier, record, original_selected, a_answers
            )
        else:
            b_result = {
                "answer": None,
                "status": "not_run_no_A_draft",
                "manual_answers": {},
                "citations": [],
                "citation_checks": [],
                "citations_correct": None,
            }

        selector_started = time.perf_counter()
        c_selection = select_evidence(record)
        c_selector_wall = time.perf_counter() - selector_started
        c_selected = _experimental_selected(c_selection)
        reusable = {}
        need_generation = set()
        for manual_id, item_answer in a_answers.items():
            if (
                manual_id in c_selected
                and set(item_answer.get("source_ids", [])).issubset(
                    set(c_selected[manual_id])
                )
            ):
                reusable[manual_id] = item_answer
        for manual_id in c_selected:
            if manual_id not in reusable:
                need_generation.add(manual_id)

        c_answers = dict(reusable)
        c_call_log = []
        if need_generation:
            generated, c_call_log = _generate_for_selection(
                pipe, record, c_selected, need_generation
            )
            c_answers.update(generated)
            for call in c_call_log:
                c_generation_calls.append({
                    "case_id": item["id"],
                    **_summarize_calls([call])[0],
                })

        c_result = None
        c_verifier_wall = 0.0
        if c_answers:
            verifier.score_cache.clear()
            c_result, c_verifier_wall = _verify_drafts(
                verifier, record, c_selected, c_answers
            )
        else:
            c_result = {
                "answer": "The improved selector did not select supporting passages.",
                "status": "insufficient_evidence",
                "manual_answers": {},
                "citations": [],
                "citation_checks": [],
                "citations_correct": None,
            }

        original_call_summaries = _summarize_calls(
            record.get("inference_calls", [])
        )
        a_verification = _a_verification_seconds(record)
        a_selection = _stage_seconds(record, "selection")
        a_generation = _stage_seconds(record, "generation")
        b_verification = sum(
            float(value.get("seconds", 0.0))
            for value in b_result.get("manual_answers", {}).values()
        )
        c_verification = sum(
            float(value.get("seconds", 0.0))
            for value in c_result.get("manual_answers", {}).values()
        )
        c_generation = sum(float(call.get("seconds", 0.0)) for call in c_call_log)

        # These estimates replace only the changed stages. They are explicitly
        # distinguished from measured A wall time and the offline replay duration.
        a_total = float(record.get("seconds", original["wall_seconds"]))
        b_total_estimate = max(0.0, a_total - a_verification + b_verification)
        common_stages = max(0.0, a_total - a_selection - a_generation - a_verification)
        reused_draft_cost = a_generation if reusable else 0.0
        c_total_estimate = (
            common_stages + c_selector_wall + reused_draft_cost
            + c_generation + c_verification
        )

        case_result = {
            "id": item["id"],
            "category": item["category"],
            "question": item["question"],
            "expected_manual_ids": item["manual_ids"],
            "route_manual_ids": record.get("route", {}).get("manual_ids", []),
            "route_matches_key": (
                record.get("route", {}).get("manual_ids", []) == item["manual_ids"]
            ),
            "retrieved_passages": evidence,
            "A_original": {
                "status": record.get("status"),
                "answer": record.get("answer"),
                "raw_answers": a_answers,
                "selection": record.get("selection"),
                "selected_source_ids": original_selected,
                "answer_items": record.get("answer_items", []),
                "citations": [
                    citation
                    for answer_item in record.get("answer_items", [])
                    for citation in answer_item.get("verification", {}).get("citations", [])
                ],
                "inference_calls": original_call_summaries,
                "latency": {
                    "total_wall_seconds": original["wall_seconds"],
                    "pipeline_seconds": a_total,
                    "verification_seconds": a_verification,
                    "selection_model_seconds": a_selection,
                    "generation_model_seconds": a_generation,
                },
            },
            "B_claim_level_only": b_result,
            "C_selector_plus_claim_level": {
                **c_result,
                "selection": c_selection,
                "selected_source_ids": c_selected,
                "raw_answers": c_answers,
                "reused_A_draft_manual_ids": sorted(reusable),
                "newly_generated_manual_ids": sorted(need_generation),
                "generation_calls": _summarize_calls(c_call_log),
            },
            "latency": {
                "A_verification_seconds": a_verification,
                "B_verification_seconds": b_verification,
                "C_verification_seconds": c_verification,
                "C_selector_seconds": c_selector_wall,
                "C_additional_generation_seconds": c_generation,
                "B_offline_replay_seconds": b_wall,
                "C_offline_replay_seconds": c_selector_wall + c_generation + c_verifier_wall,
                "A_total_response_seconds_measured": a_total,
                "B_total_response_seconds_estimated": b_total_estimate,
                "C_total_response_seconds_estimated": c_total_estimate,
                "total_estimate_note": (
                    "A is measured end-to-end. B/C estimates reuse the same retrieval "
                    "and A drafts where valid; C includes deterministic selection and "
                    "any additional generation actually required. Offline replay times "
                    "are also retained separately."
                ),
            },
            "independent_review": None,
        }
        cases.append(case_result)
        print(
            f"B/C {item['id']}: B={b_result.get('status')} "
            f"C={c_result.get('status')} reused={sorted(reusable)} "
            f"new_gen={sorted(need_generation)}"
        )

    total_a_calls = sum(
        len(case["A_original"]["inference_calls"]) for case in cases
    )
    payload = {
        "validation_id": "claim-level-unseen10",
        "frozen_question_file_sha256": manifest["question_file_sha256"],
        "freeze_manifest_sha256": sha256_file(FREEZE_FILE),
        "corpus_sha256": manifest["source_corpus"]["sha256"],
        "qwen": manifest["model_configuration"]["qwen"],
        "pipeline_initialization_seconds": pipeline_initialization_seconds,
        "claim_verifier_initialization_seconds": verifier.initialization_seconds,
        "evaluation_passes": {
            "A": 10,
            "B": "one offline verifier pass over A drafts",
            "C": 10,
        },
        "model_call_summary": {
            "A_original_calls": total_a_calls,
            "B_new_calls": 0,
            "C_additional_calls": len(c_generation_calls),
            "C_additional_calls_by_case": c_generation_calls,
            "notes": (
                "A selection/generation calls were made once. B reused A drafts. "
                "C reused A drafts whenever their source IDs remained selected and "
                "made calls only for otherwise-unavailable C drafts."
            ),
        },
        "measurement_note": (
            "Semantic correctness is not scored by NLI. Independent review against "
            "the frozen answer key is pending."
        ),
        "cases": cases,
    }
    write_json(RESULTS_FILE, payload)
    call_log = []
    for case in cases:
        for call in case["A_original"]["inference_calls"]:
            call_log.append({"case_id": case["id"], "variant": "A", **call})
        for call in case["C_selector_plus_claim_level"]["generation_calls"]:
            call_log.append({"case_id": case["id"], "variant": "C", **call})
    log_path = LOG_DIR / "model_calls.jsonl"
    log_path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in call_log),
        encoding="utf-8",
    )

    after_integrity = integrity_snapshot()
    after_protected = protected_hashes()
    after_pdfs = source_pdf_hashes()
    integrity = read_json(INTEGRITY_FILE)
    integrity["after"] = {
        "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        **after_integrity,
    }
    integrity["protected_existing_experiment_after"] = after_protected
    integrity["source_pdfs_after"] = after_pdfs
    integrity["existing_experiment_unchanged"] = (
        after_protected == manifest["protected_existing_claim_level_hashes"]
    )
    integrity["source_pdfs_unchanged"] = after_pdfs == manifest["source_pdf_hashes"]
    integrity["status"] = (
        "passed"
        if after_integrity["all_match"]
        and integrity["existing_experiment_unchanged"]
        and integrity["source_pdfs_unchanged"]
        else "failed"
    )
    integrity["pre_run_snapshot"] = {
        "all_match": pre_integrity["all_match"],
        "checked_count": pre_integrity["checked_count"],
    }
    write_json(INTEGRITY_FILE, integrity)

    if integrity["status"] != "passed":
        raise RuntimeError("Post-run integrity comparison failed.")
    manifest["evaluation_completed_utc"] = dt.datetime.now(dt.timezone.utc).isoformat()
    write_json(FREEZE_FILE, manifest)
    print(f"Validation pass complete. Results: {RESULTS_FILE}")
    print(f"Original-file integrity: {after_integrity['unchanged_count']}/"
          f"{after_integrity['baseline_file_count']} unchanged.")
    print(f"A calls: {total_a_calls}; C additional calls: {len(c_generation_calls)}.")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action",
        choices=("freeze", "run"),
        help="freeze the question/key and implementation hashes, or run the single pass",
    )
    args = parser.parse_args()
    if args.action == "freeze":
        create_freeze()
    else:
        run_evaluation()


if __name__ == "__main__":
    main()
