import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipeline import Pipeline, VERSION as PIPELINE_VERSION


FILES_TO_FREEZE = (
    "README.md",
    "app.py",
    "environment.py",
    "ingest.py",
    "legacy_rules.py",
    "manuals.json",
    "original_ui_assets.py",
    "pipeline.py",
    "retrieval.py",
    "routing.py",
    "tests/run_holdout.py",
    "tests/run_regressions.py",
    "tests/test_pipeline.py",
)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_freeze(question_path: Path, manifest_path: Path) -> dict:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if sha256(question_path) != manifest["question_key_sha256"]:
        raise RuntimeError("The frozen holdout questions or answer key changed.")
    for relative_path, expected in manifest["implementation_sha256"].items():
        if sha256(ROOT / relative_path) != expected:
            raise RuntimeError(f"Frozen implementation file changed: {relative_path}")
    return manifest


def main() -> None:
    holdout_dir = ROOT / "holdout"
    question_path = holdout_dir / "QUESTIONS_AND_ANSWER_KEY.json"
    manifest_path = holdout_dir / "FREEZE_MANIFEST.json"
    manifest = verify_freeze(question_path, manifest_path)
    key = json.loads(question_path.read_text(encoding="utf-8"))
    pipeline = Pipeline()
    if pipeline.corpus["corpus_sha256"] != key["source_corpus_sha256"]:
        raise RuntimeError("The frozen holdout corpus does not match the loaded corpus.")

    result = {
        "holdout_id": key["holdout_id"],
        "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "question_key_sha256": manifest["question_key_sha256"],
        "implementation_sha256": manifest["implementation_sha256"],
        "corpus_sha256": pipeline.corpus["corpus_sha256"],
        "model": pipeline.model_record,
        "configuration": {
            "pipeline_version": PIPELINE_VERSION,
            "model_name": pipeline.model_record["name"],
            "model_digest": pipeline.model_record["digest"],
            "options": pipeline.options,
            "prompt_sha256": pipeline.prompt_sha256,
            "inference_policy": "One ask() pass per frozen question; no retries or prompt changes.",
        },
        "cases": [],
    }
    for item in key["questions"]:
        record = pipeline.ask(item["question"], persist=False)
        row = {
            "id": item["id"],
            "category": item["category"],
            "question": item["question"],
            "answer_key": item,
            "answer_record": record,
            "selected_unit_ids": [
                unit["unit_id"]
                for unit in record.get("retrieval", {}).get("evidence", {}).values()
            ],
            "selected_manual_ids": record.get("searched_manuals", []),
            "citation_manuals_and_pages": record.get("citations", []),
            "response_seconds": record.get("seconds"),
            "inference_calls": record.get("inference_calls", []),
            "inference_call_count": len(record.get("inference_calls", [])),
        }
        result["cases"].append(row)
        print(
            json.dumps(
                {
                    "id": item["id"],
                    "status": record.get("status"),
                    "answer": record.get("answer"),
                    "selected_unit_ids": row["selected_unit_ids"],
                    "seconds": record.get("seconds"),
                    "inference_calls": row["inference_call_count"],
                    "error": record.get("error"),
                },
                ensure_ascii=True,
            )
        )

    result["question_count"] = len(result["cases"])
    result["inference_call_count"] = sum(
        case["inference_call_count"] for case in result["cases"]
    )
    output = holdout_dir / "VALIDATION_RESULTS.json"
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved frozen holdout results: {output}")


if __name__ == "__main__":
    main()
