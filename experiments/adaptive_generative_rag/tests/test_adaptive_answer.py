import unittest

from adaptive_answer import answer_intent, validate_claim


class AdaptiveAnswerTests(unittest.TestCase):
    def test_intent_classes(self):
        self.assertEqual(answer_intent("What activates the heated exterior mirrors?"), "direct")
        self.assertEqual(answer_intent("What exact code works for every Mach-E?"), "direct")
        self.assertEqual(answer_intent("Explain how Lane Tracing Assist works"), "explanation")
        self.assertEqual(answer_intent("Compare the Bronco and Mach-E phone calls"), "comparison")
        self.assertEqual(answer_intent("Synthesize the supported fuel-saving conditions"), "synthesis")

    def test_claim_validation_rejects_invented_number_and_wrong_owner(self):
        evidence = {"E1": {"manual_id": "a", "text": "The pump primes for 5 seconds.", "section": "Pump", "pdf_pages": [2]}}
        self.assertIsNotNone(validate_claim({"text": "The pump primes for 5 seconds.", "source_ids": ["E1"]}, evidence, {}, ["a"]))
        self.assertIsNone(validate_claim({"text": "The pump primes for 10 seconds.", "source_ids": ["E1"]}, evidence, {}, ["a"]))
        self.assertIsNone(validate_claim({"text": "The pump primes for 5 seconds.", "source_ids": ["E1"]}, evidence, {}, ["b"]))

    def test_claim_validation_rejects_unrelated_subject(self):
        evidence = {"E1": {"manual_id": "a", "text": "The rear cupholder is in the center console.", "section": "Cupholders", "pdf_pages": [4]}}
        self.assertIsNone(validate_claim(
            {"text": "The engine oil capacity is 8 liters.", "source_ids": ["E1"]},
            evidence,
            {},
            ["a"],
        ))

    def test_claim_validation_rejects_negation_without_source_support(self):
        evidence = {"E1": {"manual_id": "a", "text": "The parking brake activates when the pedal is held.", "section": "Parking brake", "pdf_pages": [5]}}
        self.assertIsNone(validate_claim(
            {"text": "The parking brake does not activate while parked.", "source_ids": ["E1"]},
            evidence,
            {},
            ["a"],
        ))


if __name__ == "__main__":
    unittest.main()
