"""Replay the saved unseen10 questions without Qwen inference."""
import json
import statistics
from pathlib import Path

from environment import ROOT
from pipeline import Pipeline, latest_corpus
from retrieval import SharedIndex
from routing import resolve


SOURCE = (
    ROOT.parent
    / "claim_level"
    / "validation_unseen10"
    / "QUESTIONS_AND_ANSWER_KEY.json"
)


def main() -> None:
    source = json.loads(SOURCE.read_text(encoding="utf-8"))
    corpus = latest_corpus()
    index = SharedIndex(corpus)
    pipeline = object.__new__(Pipeline)
    pipeline.manual_by_id = {row["manual_id"]: row for row in corpus["manuals"]}
    results = []
    for case in source["questions"]:
        route = resolve(case["question"], [], corpus["manuals"])
        retrieval = index.retrieve(route)
        refused = {
            "manuals": {
                manual_id: {"supported": False, "source_ids": []}
                for manual_id in route["manual_ids"]
            }
        }
        selected, audit = pipeline._select_and_verify(
            case["question"], route, retrieval, refused
        )
        answer, citations, status = pipeline._render(
            route, retrieval.get("evidence", {}), selected
        )
        expected = case["answer_key"]
        expected_sources = expected.get("source_passages", [])
        expected_units = [item["unit_id"] for item in expected_sources if item.get("unit_id")]
        selected_units = {
            retrieval["evidence"][source_id]["unit_id"]
            for source_ids in selected.values()
            for source_id in source_ids
        }
        found_units = [unit_id for unit_id in expected_units if unit_id in selected_units]
        required_citations = expected.get("relevant_pdf_pages", {})
        citation_results = []
        for citation in citations:
            if isinstance(required_citations, dict):
                allowed_pages = required_citations.get(citation["manual_id"], [])
            else:
                allowed_pages = required_citations
            citation_results.append({
                "manual_id": citation["manual_id"],
                "pages": citation["pdf_pages"],
                "page_matches_key": bool(set(citation["pdf_pages"]) & set(allowed_pages)),
            })
        expected_abstention = case.get("expected_abstention", False)
        correctly_abstained = expected_abstention and not citations
        complete_expected_source_coverage = (
            bool(expected_units) and len(found_units) == len(expected_units)
        )
        results.append({
            "case_id": case["id"],
            "category": case["category"],
            "question": case["question"],
            "expected_manual_ids": case["manual_ids"],
            "routed_manual_ids": route["manual_ids"],
            "route_matches_key": route["manual_ids"] == case["manual_ids"],
            "retrieved_source_ids": list(retrieval.get("evidence", {})),
            "selected_source_ids": selected,
            "selected_source_units": sorted(selected_units),
            "expected_source_units": expected_units,
            "expected_source_units_found": found_units,
            "complete_expected_source_coverage": complete_expected_source_coverage,
            "expected_abstention": expected_abstention,
            "correct_abstention": correctly_abstained,
            "citation_results": citation_results,
            "status": status,
            "selection_audit": audit,
            "answer": answer,
            "retrieval_seconds": retrieval.get("seconds"),
        })

    report = {
        "label": "Saved unseen10 offline regression; no Qwen inference",
        "source_questions": str(SOURCE),
        "corpus_sha256": corpus["corpus_sha256"],
        "index_initialization_seconds": index.initialization_seconds,
        "question_count": len(results),
        "inference_calls": 0,
        "route_matches": sum(row["route_matches_key"] for row in results),
        "complete_expected_source_coverage": sum(
            row["complete_expected_source_coverage"] for row in results
        ),
        "correct_abstentions": sum(row["correct_abstention"] for row in results),
        "citation_count": sum(len(row["citation_results"]) for row in results),
        "citation_pages_matching_key": sum(
            citation["page_matches_key"]
            for row in results for citation in row["citation_results"]
        ),
        "median_retrieval_seconds": statistics.median(
            row["retrieval_seconds"] for row in results if row["retrieval_seconds"] is not None
        ),
        "cases": results,
    }
    out = ROOT / "results" / "unseen10-regression.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "cases"}, indent=2))
    for row in results:
        print(
            row["case_id"],
            "route=" + str(row["route_matches_key"]),
            "source_coverage=" + str(row["complete_expected_source_coverage"]),
            "abstain=" + str(row["correct_abstention"]),
            "citations=" + str(row["citation_results"]),
        )


if __name__ == "__main__":
    main()
