import unittest

from pipeline import Pipeline, assess_relevance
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


class RoutingTests(unittest.TestCase):
    def test_explicit_manual_is_not_overridden_by_each_vehicle_language(self):
        route = resolve("For each vehicle, what does the Ford Bronco say about spot lamps?", [], MANUALS)
        self.assertEqual(route["manual_ids"], ["ford_bronco_2024"])

    def test_comparison_keeps_both_manuals_separate(self):
        route = resolve("Compare the Bronco and Mustang Mach-E wireless chargers.", [], MANUALS)
        self.assertEqual(
            route["manual_ids"],
            ["ford_bronco_2024", "ford_mustang_mache_2024"],
        )
        self.assertTrue(route["comparison"])


class EvidenceGateTests(unittest.TestCase):
    def test_requested_speed_and_duration_must_be_in_source(self):
        manual = MANUALS[0]
        question = "At what speeds does the system warn and intervene?"
        evidence = [{
            "section": "Active Blind Spot Detection",
            "text": "The system warns above 12 mph. Steering intervention is available above 40 mph.",
        }]
        assessment = assess_relevance(question, manual, evidence)
        self.assertTrue(assessment["requested_value_ok"])

        missing = assess_relevance(question, manual, [{
            "section": "Active Blind Spot Detection",
            "text": "The system warns when a vehicle approaches.",
        }])
        self.assertFalse(missing["requested_value_ok"])

    def test_speed_is_not_accepted_as_numeric_stopping_distance(self):
        question = (
            "What exact stopping distance in meters does the system specify?"
        )
        manual = {
            "vehicle": "Toyota Land Cruiser",
            "model": "Land Cruiser",
            "aliases": ["toyota", "land cruiser"],
        }
        source = [{
            "section": "Emergency Driving Stop System",
            "text": "The system automatically decelerates and stops within its lane "
                    "at approximately 30 mph (50 km/h) or more.",
        }]
        assessment = assess_relevance(question, manual, source)
        self.assertFalse(assessment["requested_value_ok"])

    def test_related_trailer_text_is_not_accepted_as_towing_capacity(self):
        question = (
            "What exact towing capacity in kilograms does the Toyota Land Cruiser "
            "driving-support excerpt specify?"
        )
        manual = {
            "vehicle": "Toyota Land Cruiser",
            "model": "Land Cruiser",
            "aliases": ["toyota", "land cruiser"],
        }
        source = [{
            "section": "Trailer Driving Assist",
            "text": "The system supports trailer towing functionality.",
        }]
        assessment = assess_relevance(question, manual, source)
        self.assertFalse(assessment["requested_value_ok"])

    def test_selector_refusal_can_be_recovered_from_scoped_evidence(self):
        pipeline = object.__new__(Pipeline)
        manual_id = "ford_bronco_2024"
        manual = MANUALS[0]
        pipeline.manual_by_id = {manual_id: manual}
        unit = {
            "manual_id": manual_id,
            "manual_name": "Ford Bronco Guide",
            "vehicle": "Ford Bronco",
            "section": "Spot Lamps",
            "text": "The spot lamps illuminate the area in front of and to the side of your vehicle.",
            "unit_id": manual_id + ":6:test",
            "pdf_page": 6,
            "pdf_pages": [6],
        }
        retrieval = {
            "evidence": {"E1": unit},
            "candidate_scores": [{"unit_id": unit["unit_id"], "manual_id": manual_id, "score": 1.0}],
        }
        selected, audit = pipeline._select_and_verify(
            "What area do the Ford Bronco spot lamps illuminate?",
            {"query": "What area do the Ford Bronco spot lamps illuminate?", "manual_ids": [manual_id]},
            retrieval,
            {"manuals": {manual_id: {"supported": False, "source_ids": []}}},
        )
        self.assertEqual(selected[manual_id], ["E1"])
        self.assertTrue(audit[manual_id]["refusal_recovered_by_ranked_evidence"])

        answer, citations, status = pipeline._render(
            {"manual_ids": [manual_id]}, retrieval["evidence"], selected
        )
        self.assertIn(unit["text"], answer)
        self.assertEqual(citations[0]["pdf_pages"], [6])
        self.assertEqual(status, "verified_source_excerpt")

    def test_refusal_fallback_omits_passages_adding_only_incidental_terms(self):
        pipeline = object.__new__(Pipeline)
        manual_id = "porsche_cayenne_quickstart"
        manual = {
            "manual_id": manual_id,
            "vehicle": "Porsche Cayenne",
            "model": "Cayenne",
            "aliases": ["porsche", "cayenne"],
        }
        pipeline.manual_by_id = {manual_id: manual}
        units = [
            {
                "manual_id": manual_id,
                "manual_name": "Porsche Cayenne Guide",
                "vehicle": "Porsche Cayenne",
                "section": "Remote Entry System / Press button C on the key for approx. 1 second",
                "text": "The rear tailgate is unlocked and will open.",
                "unit_id": manual_id + ":3:target",
                "pdf_page": 3,
                "pdf_pages": [3],
            },
            {
                "manual_id": manual_id,
                "manual_name": "Porsche Cayenne Guide",
                "vehicle": "Porsche Cayenne",
                "section": "Remote Entry System / Press button B twice",
                "text": "The emergency flasher gives one long flash.",
                "unit_id": manual_id + ":3:incidental",
                "pdf_page": 3,
                "pdf_pages": [3],
            },
        ]
        retrieval = {
            "evidence": {"E1": units[0], "E2": units[1]},
            "candidate_scores": [
                {"unit_id": units[0]["unit_id"], "manual_id": manual_id, "score": 1.0},
                {"unit_id": units[1]["unit_id"], "manual_id": manual_id, "score": 0.9},
            ],
        }
        question = (
            "For the Porsche Cayenne remote key, how long should button C be pressed, "
            "and what does it do?"
        )
        selected, _ = pipeline._select_and_verify(
            question,
            {"query": question, "manual_ids": [manual_id]},
            retrieval,
            {"manuals": {manual_id: {"supported": False, "source_ids": []}}},
        )
        self.assertEqual(selected[manual_id], ["E1"])

    def test_cross_manual_selection_is_rejected(self):
        pipeline = object.__new__(Pipeline)
        pipeline.manual_by_id = {
            "ford_bronco_2024": MANUALS[0],
            "ford_mustang_mache_2024": MANUALS[1],
        }
        other = {
            "manual_id": "ford_mustang_mache_2024",
            "unit_id": "mustang:1:test",
            "text": "The switch is located on the end of the lever.",
        }
        retrieval = {"evidence": {"E2": other}, "candidate_scores": []}
        with self.assertRaises(ValueError):
            pipeline._select_and_verify(
                "Which control operates the Ford Bronco rear wiper?",
                {"query": "Which control operates the Ford Bronco rear wiper?",
                 "manual_ids": ["ford_bronco_2024"]},
                retrieval,
                {"manuals": {"ford_bronco_2024": {"supported": True, "source_ids": ["E2"]}}},
            )


if __name__ == "__main__":
    unittest.main()
