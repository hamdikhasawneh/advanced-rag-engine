"""Focused tests for isolated selector and verifier safety guards."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

from claim_verification import (
    _is_clause_fragment,
    _relevance,
    _recover_touch_lock_condition,
    _source_guard,
    split_claims,
)
from selector import select_evidence


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FOCUSED = ROOT / "reports" / "focused10"


def read_case(case_id: str) -> dict:
    return json.loads(
        (FOCUSED / f"{case_id}.json").read_text(encoding="utf-8-sig")
    )


class SelectorReplayTests(unittest.TestCase):
    def test_single_manual_rotary_evidence_is_not_refused(self) -> None:
        record = read_case("01")
        result = select_evidence(record)
        selected = result["manuals"]["porsche_cayenne_quickstart"]["source_ids"]
        self.assertIn("E1", selected)
        self.assertEqual(result["refused"], [])

    def test_comparison_selects_each_vehicle_and_excludes_neighboring_text(self) -> None:
        record = read_case("08")
        result = select_evidence(record)
        selected = {
            manual_id: item["source_ids"]
            for manual_id, item in result["manuals"].items()
        }
        self.assertIn("E2", selected["ford_bronco_2024"])
        self.assertNotIn("E3", selected["ford_bronco_2024"])
        self.assertIn("E1", selected["ford_mustang_mache_2024"])
        self.assertEqual(result["refused"], [])

    def test_cruise_question_does_not_select_hill_descent_excerpt(self) -> None:
        result = select_evidence(read_case("09"))
        bronco = result["manuals"]["ford_bronco_2024"]["source_ids"]
        self.assertIn("E1", bronco)
        self.assertNotIn("E3", bronco)

    def test_exact_mirror_temperature_keeps_only_mirror_topic_evidence(self) -> None:
        result = select_evidence(read_case("10"))
        selected = result["manuals"]["ford_mustang_mache_2024"]["source_ids"]
        self.assertEqual(selected, ["E1"])


class ClaimGuardTests(unittest.TestCase):
    def test_lane_position_question_keeps_conditional_lane_claim_relevant(self) -> None:
        relevant, _ = _relevance(
            "How long until braking begins and what happens to lane position?",
            "The system will keep the vehicle in lane (if possible).",
        )
        self.assertTrue(relevant)

    def test_infinitive_clause_is_not_mistaken_for_a_complete_claim(self) -> None:
        self.assertTrue(_is_clause_fragment("To scroll and select entries."))
        self.assertFalse(_is_clause_fragment("To set speed, press SET+."))

    def test_splitter_separates_supported_lane_fact_from_added_braking_phase(self) -> None:
        claims = split_claims(
            "During this time, the system will keep the vehicle in lane "
            "(if possible) while the vehicle is braking but not yet stopped."
        )
        self.assertGreaterEqual(len(claims), 2)
        self.assertTrue(any("in lane" in claim for claim in claims))
        self.assertTrue(any("not yet stopped" in claim for claim in claims))

    def test_numeric_unit_mismatch_is_not_accepted_by_semantic_similarity(self) -> None:
        status, _ = _source_guard(
            "The key must be within 3 meters.",
            "With the passive key within 3 ft (1 m) of the tailgate.",
            "With the passive key within 3 ft (1 m) of the tailgate.",
        )
        self.assertEqual(status, "contradicted")

    def test_unsupported_target_number_is_rejected(self) -> None:
        status, _ = _source_guard(
            "The mirrors reach 50 degrees.",
            "The heated exterior mirrors turn on.",
            "The heated exterior mirrors turn on.",
        )
        self.assertEqual(status, "insufficient")

    def test_lock_recovery_combines_key_distance_with_locking_action(self) -> None:
        unit = {
            "text": (
                "With the passive key within 3 ft (1 m) of the tailgate, touch "
                "the lock button on the top of the tailgate handle to lock."
            ),
            "manual_id": "ford_bronco_2024",
            "manual_name": "Ford Bronco 2024 Quick Reference Guide",
            "pdf_pages": [24],
        }
        recovered = _recover_touch_lock_condition(
            "How do I touch the lock button on the tailgate to lock it?",
            [("E1", unit)],
            [
                {"text": "The passive key must be within 3 ft (1 m) of the tailgate."},
                {"text": "Use the lock button on top of the handle."},
            ],
        )
        self.assertEqual(len(recovered), 1)
        self.assertIn("touch the lock button", recovered[0]["text"])
        self.assertIn("3 ft (1 m)", recovered[0]["text"])


if __name__ == "__main__":
    unittest.main()
