import unittest

import test_verification_stage1 as baseline
from pipeline import latest_corpus


class StageThree(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        baseline.VerificationReplayTests.setUpClass()
        cls.replayer = baseline.VerificationReplayTests()
        cls.units = latest_corpus()["units"]

    def test_saved_drafts(self):
        for case, facts in {
            "B02": ["immediate control", "five seconds", "Emergency Stop Assistant"],
            "B04": ["-10 mph", "+10 mph", "including 40 mph", "over 40 mph"],
            "B06": ["164 ft", "Professional: a maximum of 656 ft"],
            "P02": ["turned on", "Hood closed", "Brake pedal pressed", "D, M, N, or P",
                    "Engine, transmission, and A/C", "seat belt fastened", "SPORT PLUS will disable"],
        }.items():
            with self.subTest(case=case):
                answer = self.replayer.replay(case)["answer"] or ""
                for fact in facts:
                    self.assertIn(fact, answer)

    def test_corrected_units_and_damaged_drafts(self):
        cases = [
            ("T08", "Display: Orange", 29, "Hold the steering wheel", "faults"),
            ("BR07", "Drive mode: NORMAL. REAR ELD", 16, "when 4L is selected", "automatically engaged"),
            ("X10", "Press the button A in the central", 8, "briefly on the instrument cluster", "release lever"),
            ("P09", "Applying the parking brake P Vehicle", 13, "Vehicle is stationary", "brake pedal"),
        ]
        for case, anchor, page, required, forbidden in cases:
            with self.subTest(case=case):
                record = baseline.read(baseline.RUN / (case + ".json"))
                item = record["answer_items"][0]
                unit = next(u for u in self.units if anchor in u["text"] and u["manual_id"] == item["manual_id"])
                outcome = self.replayer.verifier.verify(item["manual_id"], item["raw_answer"],
                            ["E1"], {"E1": unit}, record["route"]["query"])
                self.assertIn(required, outcome["answer"] or "")
                self.assertNotIn(forbidden, outcome["answer"].lower())
                self.assertEqual(outcome["citations"][0]["pdf_pages"], [page])

    def test_mechanical_release_scope(self):
        from pipeline import manual_release_evidence
        record = baseline.read(baseline.RUN / "M05.json")
        query, evidence = record["question"], record["retrieval"]["evidence"]
        self.assertEqual(manual_release_evidence(query, evidence), ["E1"])
        self.assertEqual(manual_release_evidence(query.replace("open", "repair"), evidence), [])
        self.assertEqual(manual_release_evidence(query.replace("frunk", "trunk"), evidence), [])
        self.assertEqual(manual_release_evidence(query, {"E1": dict(evidence["E1"], text="Pull the lever.")}), [])
