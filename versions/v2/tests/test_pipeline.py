import unittest

from pipeline import Pipeline, _numbers_supported, _normalized_quote, _qualifiers_supported
from retrieval import is_requested_prerequisite, section_matches_topic
from routing import resolve


MANUALS = [
    {
        "manual_id": "ford_bronco_2024",
        "vehicle": "Ford Bronco",
        "model": "Bronco",
        "aliases": ["ford bronco", "bronco"],
    },
    {
        "manual_id": "ford_mustang_mache_2024",
        "vehicle": "Ford Mustang Mach-E",
        "model": "Mustang Mach-E",
        "aliases": ["mustang mach-e", "mach-e", "mustang"],
    },
]


class RoutingAndRetrievalTests(unittest.TestCase):
    def test_explicit_scope_beats_each_vehicle_wording(self):
        route = resolve(
            "For each vehicle, what does the Ford Bronco say about spot lamps?",
            [],
            MANUALS,
        )
        self.assertEqual(route["manual_ids"], ["ford_bronco_2024"])

    def test_comparison_keeps_both_manuals(self):
        route = resolve(
            "Compare the Bronco and Mustang Mach-E adaptive cruise controls.",
            [],
            MANUALS,
        )
        self.assertEqual(
            route["manual_ids"],
            ["ford_bronco_2024", "ford_mustang_mache_2024"],
        )
        self.assertTrue(route["comparison"])

    def test_named_lane_change_prerequisite_is_promoted(self):
        query = (
            "What conditions must be true before the BMW Lane Change Assistant is available?"
        )
        source_section = "LANE CHANGE ASSISTANT. / Prerequisites:"
        other_section = "HIGHWAY ASSISTANT. / Prerequisites:"
        self.assertTrue(section_matches_topic(source_section, query))
        self.assertTrue(is_requested_prerequisite(source_section, query))
        self.assertFalse(is_requested_prerequisite(other_section, query))


class ClaimValidationTests(unittest.TestCase):
    def setUp(self):
        self.manual = {
            "manual_id": "ford_bronco_2024",
            "vehicle": "Ford Bronco",
            "name": "Ford Bronco 2024 Quick Reference Guide",
        }
        self.unit = {
            "manual_id": self.manual["manual_id"],
            "manual_name": self.manual["name"],
            "vehicle": self.manual["vehicle"],
            "section": "HILL DESCENT CONTROL",
            "text": (
                "This feature can maintain vehicle speeds on downhill grades between "
                "2–20 mph (3–32 km/h). Above 20 mph (32 km/h), the system remains on "
                "but the descent speed cannot be set or maintained."
            ),
            "unit_id": "ford_bronco_2024:15:test",
            "pdf_page": 15,
            "pdf_pages": [15],
        }
        self.pipeline = object.__new__(Pipeline)
        self.pipeline.manual_by_id = {self.manual["manual_id"]: self.manual}

    def test_numeric_claim_must_match_cited_source(self):
        self.assertTrue(
            _numbers_supported(
                "It maintains speeds between 2–20 mph (3–32 km/h).",
                [self.unit],
            )
        )
        self.assertFalse(
            _numbers_supported("It maintains speeds above 25 mph.", [self.unit])
        )

    def test_quote_matching_tolerates_ocr_hyphenation(self):
        source = "The multiinformation display shows the hands-off warning."
        quote = "The multi-information display shows the hands-off warning."
        self.assertIn(_normalized_quote(quote), _normalized_quote(source))

    def test_qualifier_guard_rejects_direction_and_negation_changes(self):
        self.assertFalse(
            _qualifiers_supported(
                "The vehicle may travel below 20 mph.",
                ["The vehicle may travel above 20 mph."],
            )
        )
        self.assertFalse(
            _qualifiers_supported(
                "The system remains active.",
                ["The system is not active."],
            )
        )
        self.assertTrue(
            _qualifiers_supported(
                "The system is not active.",
                ["The system is not active."],
            )
        )

    def test_supported_claim_survives_neighboring_unsupported_claim(self):
        route = {"manual_ids": [self.manual["manual_id"]]}
        evidence = {"E1": self.unit}
        generated = {
            "claims": [
                {
                    "text": "It can maintain speeds between 2–20 mph on downhill grades.",
                    "manual_id": self.manual["manual_id"],
                    "support": [{
                        "source_id": "E1",
                        "quote": "This feature can maintain vehicle speeds on downhill grades between 2–20 mph (3–32 km/h).",
                    }],
                },
                {
                    "text": "It maintains speeds above 25 mph.",
                    "manual_id": self.manual["manual_id"],
                    "support": [{
                        "source_id": "E1",
                        "quote": "This feature can maintain vehicle speeds on downhill grades between 2–20 mph (3–32 km/h).",
                    }],
                },
            ],
            "insufficient_evidence": False,
        }
        claims, rejected = self.pipeline._validate_claims(route, evidence, generated)
        self.assertEqual(len(claims), 1)
        self.assertEqual(len(rejected), 1)
        self.assertIn("numeric", rejected[0]["reason"])

    def test_cross_manual_support_is_not_accepted(self):
        route = {"manual_ids": [self.manual["manual_id"]]}
        foreign = dict(self.unit, manual_id="ford_mustang_mache_2024")
        generated = {
            "claims": [{
                "text": "The Bronco system is active.",
                "manual_id": self.manual["manual_id"],
                "support": [{"source_id": "E1", "quote": foreign["text"]}],
            }],
            "insufficient_evidence": False,
        }
        claims, rejected = self.pipeline._validate_claims(
            route, {"E1": foreign}, generated
        )
        self.assertEqual(claims, [])
        self.assertEqual(len(rejected), 1)

    def test_comparison_answer_cites_each_manual_separately(self):
        mach_e = dict(
            self.unit,
            manual_id="ford_mustang_mache_2024",
            manual_name="Ford Mustang Mach-E 2024 Quick Reference Guide",
            vehicle="Ford Mustang Mach-E",
            unit_id="ford_mustang_mache_2024:15:test",
            pdf_pages=[18],
        )
        self.pipeline.manual_by_id[mach_e["manual_id"]] = {
            "manual_id": mach_e["manual_id"],
            "vehicle": mach_e["vehicle"],
            "name": mach_e["manual_name"],
        }
        answer, citations, status = self.pipeline._format_answer(
            {
                "query": "Compare the features in both manuals.",
                "manual_ids": [
                    self.manual["manual_id"],
                    mach_e["manual_id"],
                ],
                "comparison": True,
            },
            {"E1": self.unit, "E2": mach_e},
            [
                {
                    "text": "The Bronco fact.",
                    "manual_id": self.manual["manual_id"],
                    "source_ids": ["E1"],
                },
                {
                    "text": "The Mach-E fact.",
                    "manual_id": mach_e["manual_id"],
                    "source_ids": ["E2"],
                },
            ],
            False,
            [],
        )
        self.assertIn("**Ford Bronco:**", answer)
        self.assertIn("**Ford Mustang Mach-E:**", answer)
        self.assertIn("Ford Bronco 2024 Quick Reference Guide, PDF p. 15", answer)
        self.assertIn("Ford Mustang Mach-E 2024 Quick Reference Guide, PDF p. 18", answer)
        self.assertEqual(len(citations), 2)
        self.assertEqual(status, "grounded_answer")

    def test_prerequisite_claims_are_presented_as_a_list(self):
        answer, _, _ = self.pipeline._format_answer(
            {
                "query": "What conditions must be true?",
                "manual_ids": [self.manual["manual_id"]],
                "comparison": False,
            },
            {"E1": self.unit},
            [
                {
                    "text": "The road must be divided.",
                    "manual_id": self.manual["manual_id"],
                    "source_ids": ["E1"],
                },
                {
                    "text": "The lane markings must be visible.",
                    "manual_id": self.manual["manual_id"],
                    "source_ids": ["E1"],
                },
            ],
            False,
            [],
        )
        self.assertTrue(answer.startswith("The manual lists these conditions:"))
        self.assertIn("- The road must be divided.", answer)


if __name__ == "__main__":
    unittest.main()
