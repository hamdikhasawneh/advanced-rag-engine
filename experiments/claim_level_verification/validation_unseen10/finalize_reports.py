"""Add independent frozen-key scoring and reports to the saved validation pass."""
from __future__ import annotations

import csv
import datetime as dt
import importlib.util
import json
from pathlib import Path
from typing import Any


HERE = Path(__file__).resolve().parent
QUESTION_FILE = HERE / "QUESTIONS_AND_ANSWER_KEY.json"
RESULTS_FILE = HERE / "VALIDATION_RESULTS.json"
COMPARISON_FILE = HERE / "COMPARISON.csv"
REPORT_FILE = HERE / "VALIDATION_REPORT.md"
INTEGRITY_FILE = HERE / "INTEGRITY_REPORT.json"
RUNNER_FILE = HERE / "run_unseen_validation.py"


def variant(
    outcome: str,
    missing: int,
    causes: list[str],
    note: str,
    rejected: list[str] | None = None,
    retained: list[str] | None = None,
    supported_removed: int | None = None,
) -> dict[str, Any]:
    return {
        "semantic_outcome": outcome,
        "correct_and_complete": outcome == "complete",
        "partially_correct": outcome == "partial",
        "incorrect_answer": outcome == "incorrect",
        "correct_abstention": outcome == "correct_abstention",
        "false_refusal": outcome == "false_refusal",
        "not_run": outcome == "not_run",
        "required_fact_items_missing_or_incomplete": missing,
        "supported_key_items_removed_by_verification": (
            missing if supported_removed is None else supported_removed
        ),
        "failure_classes": causes,
        "unsupported_draft_claims_rejected": rejected or [],
        "unsupported_claims_retained_in_final": retained or [],
        "review_note": note,
    }


REVIEWS: dict[str, dict[str, Any]] = {
    "U01": {
        "evidence_diagnosis": (
            "The spot-lamp passage was retrieved as E1 and selected by A. The raw "
            "draft states both required illuminated areas; only A's final verifier "
            "refused it."
        ),
        "A": variant("false_refusal", 2, ["verification"],
                     "Whole-answer verification rejected a supported complete draft."),
        "B": variant("complete", 0, [], "Both requested illuminated areas are present."),
        "C": variant("complete", 0, [], "Both requested illuminated areas are present."),
    },
    "U02": {
        "evidence_diagnosis": (
            "The retrieved and selected Mach-E passage exactly says to use the switch "
            "on the end of the lever. A retained it; B/C rejected the same correct "
            "draft as insufficient despite the direct match."
        ),
        "A": variant("complete", 0, [], "Correct control and operation are stated."),
        "B": variant("false_refusal", 1, ["verification"],
                     "Claim verifier rejected the exact supported control instruction."),
        "C": variant("false_refusal", 1, ["verification"],
                     "Same verifier rejection; selector retained the relevant E1."),
    },
    "U03": {
        "evidence_diagnosis": (
            "The complete BMW page-16 passage was retrieved and selected. The raw "
            "draft gives both strict thresholds, but overgeneralizes the acute-warning "
            "trigger: the source conditions that warning on a turn-indicator action "
            "or lane change. The compound claim also contains the supported "
            "nonresponse/intervention condition, which B/C discard with it."
        ),
        "unsupported_draft_claims": [
            "Acute warning is described as triggered merely by a vehicle being in or approaching the blind spot; source requires the stated turn-indicator/lane-change condition."
        ],
        "A": variant("partial", 2, ["generation", "verification"],
                     "A keeps only >40 mph and omits the >12 mph warning threshold and intervention conditions.",
                     rejected=["Overgeneralized acute-warning trigger; not retained in the final answer."]),
        "B": variant("partial", 1, ["generation", "verification"],
                     "Both >12 mph and >40 mph remain correct; the required intervention condition is dropped with the compound claim.",
                     rejected=["Overgeneralized acute-warning trigger; not retained in the final answer."]),
        "C": variant("partial", 1, ["generation", "verification"],
                     "Same supported thresholds remain, but the compound claim rejection loses the intervention condition.",
                     rejected=["Overgeneralized acute-warning trigger; not retained in the final answer."]),
    },
    "U04": {
        "evidence_diagnosis": (
            "The selected page-3 unit's body contains the unlock/open effect, while "
            "its section metadata contains 'Press button C ... approx. 1 second.' "
            "A keeps the effect but drops control/duration; B/C keep control/duration "
            "but call the requested effect irrelevant. The answer key also requires "
            "that the tailgate opens, which A's draft does not state."
        ),
        "A": variant("partial", 3, ["retrieval", "verification"],
                     "The final omits button C and approximately 1 second; the draft also omits that the tailgate will open.",
                     supported_removed=2),
        "B": variant("partial", 1, ["verification"],
                     "Control and duration are correct; the verifier wrongly drops the asked-for unlock/open effect."),
        "C": variant("partial", 1, ["verification"],
                     "Control and duration are correct; the verifier wrongly drops the asked-for unlock/open effect."),
    },
    "U05": {
        "evidence_diagnosis": (
            "All four conditions were in retrieved and selected E1. A removes the "
            "ignition condition. B/C turn the bullet-form draft into a false refusal: "
            "ignition is labeled insufficient and engine/position claims are labeled "
            "not responsive despite being explicitly asked."
        ),
        "A": variant("partial", 1, ["verification"],
                     "Engine-off, visual-contact and receiver-range conditions remain; ignition-on is lost."),
        "B": variant("false_refusal", 4, ["verification"],
                     "Every required condition is removed or rejected as irrelevant/insufficient."),
        "C": variant("false_refusal", 4, ["verification"],
                     "Same relevance and bullet-segmentation failure as B."),
    },
    "U06": {
        "evidence_diagnosis": (
            "Correct E1 (highways/expressways) and E2 (not junctions) were retrieved "
            "and selected. A/B omit both. The claim verifier marks the E1 highway fact "
            "contradicted by unrelated E4 lane restrictions; B also drops the "
            "junction fact. C retains the junction restriction but adds the unsupported "
            "expansion 'LTA (Lane Departure Warning)'—the cited passage only says LTA."
        ),
        "unsupported_draft_claims": [
            "C expands LTA as 'Lane Departure Warning'; this expansion is not in the source passage and is not the manual's supported expansion."
        ],
        "A": variant("partial", 2, ["verification"],
                     "Keeps the LTA link but misses highways/expressways and the junction restriction."),
        "B": variant("partial", 2, ["selection", "verification"],
                     "Keeps only the LTA link; verifier selects contradictory E4 over supporting E1 for the road-type claim."),
        "C": variant("incorrect", 1, ["generation", "selection", "verification"],
                     "Correctly states the junction restriction but omits highway/expressway use and retains an unsupported LTA expansion.",
                     retained=["LTA (Lane Departure Warning)"]),
    },
    "U07": {
        "evidence_diagnosis": (
            "Both correct charger passages were retrieved and selected. A falsely "
            "refuses the complete two-manual raw answer. B/C retain some Qi/device "
            "description but mark the requested one-device limits and power-state "
            "conditions irrelevant or insufficient, leaving the comparison incomplete."
        ),
        "A": variant("false_refusal", 2, ["verification"],
                     "Original whole-answer verifier refuses both supported manual answers."),
        "B": variant("partial", 2, ["verification"],
                     "Both manual-specific answers are partial; required limits/conditions are removed."),
        "C": variant("partial", 2, ["verification"],
                     "Same saved drafts and verifier behavior as B; selector chose the correct evidence."),
    },
    "U08": {
        "evidence_diagnosis": (
            "Both pairing passages were retrieved and selected. A's final truncates "
            "the steps. B/C split numbered procedures into standalone numerals and "
            "short fragments, then label the requested actions irrelevant/contradicted "
            "and refuse both manuals."
        ),
        "A": variant("partial", 2, ["verification"],
                     "Keeps only fragments of the Bronco and Mach-E initial pairing sequences."),
        "B": variant("false_refusal", 2, ["generation", "verification"],
                     "Numbered-procedure segmentation prevents preservation of supported steps."),
        "C": variant("false_refusal", 2, ["generation", "verification"],
                     "Same reused drafts and claim-splitting failure as B."),
    },
    "U09": {
        "evidence_diagnosis": (
            "The retrieved E1/E2 passages concern Traffic Jam Assist, not Emergency "
            "Driving Stop. The required stopping-distance evidence is absent from "
            "retrieval. A abstains; B has no A draft and was not run; C selects the "
            "related wrong-system passages, generates unsupported EDSS claims from "
            "them, then rejects them and abstains."
        ),
        "unsupported_draft_claims": [
            "C transfers the below-30-mph Traffic Jam Assist condition to the requested Emergency Driving Stop question."
        ],
        "A": variant("correct_abstention", 0, ["retrieval"],
                     "Correct abstention; relevant EDSS evidence was not retrieved."),
        "B": variant("not_run", 0, ["retrieval"],
                     "No A draft existed, so B verification was not run; this is not evidence of verifier performance."),
        "C": variant("correct_abstention", 0, ["retrieval", "selection", "generation"],
                     "Final abstains after rejecting the wrong-system generation; expected outcome is abstention.",
                     rejected=["Unsupported transfer of the TJA speed/warning condition to EDSS."]),
    },
    "U10": {
        "evidence_diagnosis": (
            "The supplied Porsche guide has no MHz frequency; retrieved HomeLink setup "
            "passages do not establish one. A/B/C all abstain. A's draft asserts the "
            "absence without retrieved support; C additionally misreads QR/video setup "
            "text as a signal property. The unsupported additions do not survive."
        ),
        "unsupported_draft_claims": [
            "The negative claim that the guide specifies no MHz frequency is not supported by the selected passages (although full-PDF review confirms the requested value is absent).",
            "C interprets the QR/video setup reference as a HomeLink transmission-signal property."
        ],
        "A": variant("correct_abstention", 0, [],
                     "Correct abstention on an unsupported frequency request; raw absence claim is not retained."),
        "B": variant("correct_abstention", 0, ["generation", "verification"],
                     "Correct abstention after rejecting claims not grounded in retrieved passages.",
                     rejected=["Unsupported-by-retrieval frequency-absence claim and unrelated profile detail."]),
        "C": variant("correct_abstention", 0, ["generation", "verification"],
                     "Correct abstention; the generated QR/signal inference is rejected.",
                     rejected=["Unsupported frequency-absence claim and QR/signal inference."]),
    },
}


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def citation_counts(cases: list[dict[str, Any]]) -> dict[str, tuple[int, int]]:
    result: dict[str, tuple[int, int]] = {}
    for label, key in (
        ("A", "A_original"),
        ("B", "B_claim_level_only"),
        ("C", "C_selector_plus_claim_level"),
    ):
        total = correct = 0
        for case in cases:
            answer = case[key]
            if label == "A":
                checks = [
                    bool(item.get("manual_id") and item.get("pdf_pages"))
                    for item in answer.get("citations", [])
                ]
            else:
                checks = [
                    item.get("correct") is True
                    for item in answer.get("citation_checks", [])
                ]
            total += len(checks)
            correct += sum(checks)
        result[label] = correct, total
    return result


def build_report(
    results: dict[str, Any],
    key: dict[str, Any],
    metrics: dict[str, dict[str, Any]],
    citations: dict[str, tuple[int, int]],
    integrity: dict[str, Any],
) -> str:
    manifest_path = HERE / "FREEZE_MANIFEST.json"
    manifest = read_json(manifest_path)
    qwen = manifest["model_configuration"]["qwen"]
    lines = [
        "# Independent Validation — Claim-Level Qwen RAG",
        "",
        "## Protocol and scoring",
        "",
        "Exactly 10 frozen unseen questions were evaluated. The saved question inventory excluded "
        "105 prior question texts. A ran once; B reused A drafts/evidence with the claim verifier "
        "and made no new model calls; C used the frozen selector/verifier and generated only where "
        "an A draft could not be reused. No tuning or post-freeze question changes were made.",
        "",
        f"Model: `{qwen['name']}` (`{qwen['digest'][:16]}…`); A made "
        f"{results['model_call_summary']['A_original_calls']} calls, B made 0, and C made "
        f"{results['model_call_summary']['C_additional_calls']} additional generations "
        f"(U06, U09, U10).",
        "",
        "The automated fields are the recorded pipeline/verifier statuses, claim decisions, "
        "citations and timings; they are not semantic accuracy scores. The outcome counts below "
        "are an independent manual comparison against the frozen answer key and retrieved source "
        "passages. `Correct abstention` applies only to U09/U10. B/U09 is separately marked not "
        "run because A produced no draft.",
        "",
        "## Side-by-side metrics",
        "",
        "| Metric | Original A | Claim-level only B | Selector + claim-level C |",
        "|---|---:|---:|---:|",
    ]
    metric_names = [
        ("Correct and complete answers", "complete"),
        ("Partially correct answers", "partial"),
        ("Incorrect answers", "incorrect"),
        ("Correct abstentions", "correct_abstention"),
        ("False refusals", "false_refusal"),
        ("Not run (no A draft)", "not_run"),
        ("Unsupported claims retained in final", "unsupported_final"),
        ("Supported key-fact items removed by verification", "removed"),
    ]
    for display, name in metric_names:
        lines.append(
            f"| {display} | {metrics['A'][name]} | {metrics['B'][name]} | {metrics['C'][name]} |"
        )
    lines.extend([
        f"| Manual/page citation accuracy | {citations['A'][0]}/{citations['A'][1]} | "
        f"{citations['B'][0]}/{citations['B'][1]} | "
        f"{citations['C'][0]}/{citations['C'][1]} |",
        f"| Median verification latency | {metrics['A']['median_verify']:.2f}s | "
        f"{metrics['B']['median_verify']:.2f}s | {metrics['C']['median_verify']:.2f}s |",
        f"| Median total response latency | {metrics['A']['median_total']:.2f}s measured | "
        f"{metrics['B']['median_total']:.2f}s estimated | "
        f"{metrics['C']['median_total']:.2f}s estimated |",
        "",
        "B/C verification latency is offline replay time for the saved drafts. C's total is a "
        "reconstruction with deterministic selection and the 3 actual additional generation "
        "times; it is not a second live end-to-end pass. Median verification cost rose by about "
        "0.11s for B and 0.33s for C versus A. C's three extra generations took 35.16s in total.",
        "",
        "Citation accuracy is manual/page-reference accuracy among issued citations. It does not "
        "mean every cited passage supports every clause; notably, C's U06 LTA expansion is not "
        "supported by the cited text.",
        "",
        "## Case-by-case findings",
        "",
    ])
    for question in key["questions"]:
        case_id = question["id"]
        review = REVIEWS[case_id]
        outcomes = ", ".join(
            f"{label}={review[label]['semantic_outcome']}"
            for label in ("A", "B", "C")
        )
        lines.append(
            f"- **{case_id} — {outcomes}.** {review['evidence_diagnosis']} "
            f"A/B/C causes: "
            + "; ".join(
                f"{label}: {review[label]['review_note']}"
                for label in ("A", "B", "C")
            )
        )
    lines.extend([
        "",
        "Raw A drafts, selected/retrieved passage text, B/C claim decisions (including source IDs "
        "and rejection reasons), final answers, and citation checks are retained per case in "
        "[VALIDATION_RESULTS.json](./VALIDATION_RESULTS.json). The frozen keys and page excerpts "
        "are in [QUESTIONS_AND_ANSWER_KEY.json](./QUESTIONS_AND_ANSWER_KEY.json).",
        "",
        "## Recommendation",
        "",
        "**Option 2 — Needs further improvement.** C had three false refusals "
        "(U02, U05, U08), compared with A's two (U01, U07), and it "
        "retained an unsupported LTA expansion in U06. Claim-level verification often removed "
        "supported details, while structured procedures and compound claims still trigger "
        "rejection. The unseen results do not justify integration.",
        "",
        "No integration was performed. Original-project integrity: "
        f"{integrity['after']['unchanged_count']}/{integrity['after']['baseline_file_count']} "
        f"baseline files unchanged; protected prior experiment and source-PDF checks: "
        f"{integrity['status']}. See [INTEGRITY_REPORT.json](./INTEGRITY_REPORT.json).",
    ])
    return "\n".join(lines) + "\n"


def main() -> None:
    key = read_json(QUESTION_FILE)
    results = read_json(RESULTS_FILE)
    if len(results["cases"]) != 10 or len(key["questions"]) != 10:
        raise ValueError("Finalization requires exactly ten frozen cases.")
    if set(REVIEWS) != {case["id"] for case in results["cases"]}:
        raise ValueError("Independent review IDs do not match the saved evaluation.")

    labels = {
        "A": "A_original",
        "B": "B_claim_level_only",
        "C": "C_selector_plus_claim_level",
    }
    aggregate = {
        label: {
            "complete": 0,
            "partial": 0,
            "incorrect": 0,
            "correct_abstention": 0,
            "false_refusal": 0,
            "not_run": 0,
            "unsupported_final": 0,
            "removed": 0,
        }
        for label in labels
    }

    for case in results["cases"]:
        review = REVIEWS[case["id"]]
        case["independent_review"] = {
            "reviewed_against_frozen_key_and_source_passages": True,
            "semantic_scoring_is_manual_not_verifier_confidence": True,
            **review,
        }
        for label, key_name in labels.items():
            finding = review[label]
            aggregate[label][finding["semantic_outcome"]] += 1
            aggregate[label]["removed"] += finding[
                "supported_key_items_removed_by_verification"
            ]
            aggregate[label]["unsupported_final"] += len(
                finding["unsupported_claims_retained_in_final"]
            )
            answer = case[key_name]
            if label == "A":
                refs = answer.get("citations", [])
                finding["citation_references_manual_page_correct"] = (
                    all(bool(item.get("manual_id") and item.get("pdf_pages")) for item in refs)
                    if refs else None
                )
            else:
                checks = answer.get("citation_checks", [])
                finding["citation_references_manual_page_correct"] = (
                    all(item.get("correct") is True for item in checks)
                    if checks else None
                )

    citations = citation_counts(results["cases"])
    latencies = {
        "A": (
            [case["A_original"]["latency"]["verification_seconds"] for case in results["cases"]],
            [case["A_original"]["latency"]["total_wall_seconds"] for case in results["cases"]],
        ),
        "B": (
            [case["latency"]["B_verification_seconds"] for case in results["cases"]],
            [case["latency"]["B_total_response_seconds_estimated"] for case in results["cases"]],
        ),
        "C": (
            [case["latency"]["C_verification_seconds"] for case in results["cases"]],
            [case["latency"]["C_total_response_seconds_estimated"] for case in results["cases"]],
        ),
    }
    import statistics

    for label, (verification, total) in latencies.items():
        aggregate[label]["median_verify"] = statistics.median(verification)
        aggregate[label]["median_total"] = statistics.median(total)
        aggregate[label]["citation_correct"] = citations[label][0]
        aggregate[label]["citation_total"] = citations[label][1]

    results["independent_scoring"] = {
        "method": "Manual semantic review against the frozen answer key and saved source passages.",
        "automated_semantic_score": False,
        "metrics": aggregate,
        "citation_accuracy_denominator": (
            "Issued citations checked for correct manual and PDF page; support of every individual claim is separately reviewed."
        ),
        "supported_key_item_removal_denominator": (
            "Required answer-key fact items present in the applicable draft but not fully retained in the final answer."
        ),
    }
    results["measurement_note"] = (
        "Semantic outcome labels and claim correctness are independent manual review against "
        "the frozen answer key; verifier status/NLI are reported only as automated diagnostics."
    )
    write_json(RESULTS_FILE, results)

    with COMPARISON_FILE.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=[
            "case_id", "category", "question", "expected_answer",
            "A_outcome", "A_final_answer", "B_outcome", "B_final_answer",
            "C_outcome", "C_final_answer", "A_supported_items_removed",
            "B_supported_items_removed", "C_supported_items_removed",
            "failure_classes", "evidence_and_cause",
        ])
        writer.writeheader()
        for question in key["questions"]:
            case = next(row for row in results["cases"] if row["id"] == question["id"])
            review = REVIEWS[question["id"]]
            writer.writerow({
                "case_id": question["id"],
                "category": question["category"],
                "question": question["question"],
                "expected_answer": question["answer_key"]["expected_answer"],
                "A_outcome": review["A"]["semantic_outcome"],
                "A_final_answer": case["A_original"].get("answer") or "",
                "B_outcome": review["B"]["semantic_outcome"],
                "B_final_answer": case["B_claim_level_only"].get("answer") or "",
                "C_outcome": review["C"]["semantic_outcome"],
                "C_final_answer": case["C_selector_plus_claim_level"].get("answer") or "",
                "A_supported_items_removed": review["A"]["supported_key_items_removed_by_verification"],
                "B_supported_items_removed": review["B"]["supported_key_items_removed_by_verification"],
                "C_supported_items_removed": review["C"]["supported_key_items_removed_by_verification"],
                "failure_classes": ";".join(sorted({
                    cause
                    for label in ("A", "B", "C")
                    for cause in review[label]["failure_classes"]
                })),
                "evidence_and_cause": review["evidence_diagnosis"],
            })

    spec = importlib.util.spec_from_file_location("validation_runner", RUNNER_FILE)
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load the integrity checker.")
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    integrity = read_json(INTEGRITY_FILE)
    after = runner.integrity_snapshot()
    protected = runner.protected_hashes()
    pdfs = runner.source_pdf_hashes()
    integrity["finalization_check"] = {
        "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        **after,
    }
    integrity["protected_existing_experiment_final"] = protected
    integrity["source_pdfs_final"] = pdfs
    integrity["existing_experiment_unchanged"] = (
        protected == read_json(HERE / "FREEZE_MANIFEST.json")[
            "protected_existing_claim_level_hashes"
        ]
    )
    integrity["source_pdfs_unchanged"] = (
        pdfs == read_json(HERE / "FREEZE_MANIFEST.json")["source_pdf_hashes"]
    )
    integrity["status"] = (
        "passed"
        if after["all_match"]
        and integrity["existing_experiment_unchanged"]
        and integrity["source_pdfs_unchanged"]
        else "failed"
    )
    write_json(INTEGRITY_FILE, integrity)
    REPORT_FILE.write_text(
        build_report(results, key, aggregate, citations, integrity),
        encoding="utf-8",
    )
    if integrity["status"] != "passed":
        raise RuntimeError("Final integrity verification failed.")
    print("Independent scoring and all requested reports saved.")
    print(f"Integrity: {after['unchanged_count']}/{after['baseline_file_count']} original files unchanged.")


if __name__ == "__main__":
    main()
