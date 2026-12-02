import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipeline import Pipeline
from routing import resolve


CASES = {
    "H01": (
        "What conditions must be true before the BMW Lane Change Assistant is available?",
        "bmw_adas_2024:12:d09d9fe4d1cb",
    ),
    "H05": (
        "What does the Toyota Land Cruiser LTA display when it detects the driver is not "
        "holding the steering wheel, and what happens if the driver grips it?",
        "toyota_land_cruiser_2027_assistance:16:61c78188f7e7",
    ),
}


def main() -> None:
    pipeline = Pipeline()
    result = {
        "created_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "model": pipeline.model_record,
        "corpus_sha256": pipeline.corpus["corpus_sha256"],
        "cases": {},
    }

    for case_id, (question, expected_unit_id) in CASES.items():
        route = resolve(question, [], pipeline.manuals)
        retrieval = pipeline.index.retrieve(route)
        selected_units = [
            unit["unit_id"] for unit in retrieval.get("evidence", {}).values()
        ]
        record = pipeline.ask(question, persist=True)
        result["cases"][case_id] = {
            "question": question,
            "expected_unit_id": expected_unit_id,
            "expected_unit_selected": expected_unit_id in selected_units,
            "selected_unit_ids": selected_units,
            "retrieval_seconds": retrieval.get("seconds"),
            "cache_hit_for_answer": record.get("retrieval", {}).get("cache_hit"),
            "answer_record": record,
        }
        print(
            json.dumps(
                {
                    "case": case_id,
                    "expected_unit_selected": expected_unit_id in selected_units,
                    "selected_unit_ids": selected_units,
                    "status": record.get("status"),
                    "answer": record.get("answer"),
                    "seconds": record.get("seconds"),
                    "error": record.get("error"),
                },
                ensure_ascii=False,
            )
        )

    destination = ROOT / "results" / "regression-h01-h05.json"
    with destination.open("w", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
    print(f"Saved regression record: {destination}")


if __name__ == "__main__":
    main()
