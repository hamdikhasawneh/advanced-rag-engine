import unittest
import test_verification_stage1 as fixtures


class AlignmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.VerificationReplayTests.setUpClass()
        cls.verifier = fixtures.VerificationReplayTests.verifier

    def replay(self, case, draft):
        r = fixtures.read(fixtures.ROOT / f'reports/holdout20/{case:02}.json')
        doc = r['answer_items'][0]['manual_id']
        return self.verifier.verify(doc, draft, r['selection']['manuals'][doc]['source_ids'],
                                    r['retrieval']['evidence'], r['route']['query'])

    def test_unsafe_substitutions(self):
        cases = [
            (1, 'Use the heated seat button to match the temperature.', 'heated seat', 'DUAL button'),
            (1, 'Every vehicle includes the dual climate feature.', 'Every vehicle', 'If equipped'),
            (3, 'Only a flat battery permits mechanical release.', 'Only', 'completely depleted'),
            (9, 'The seat always moves exactly 2 in.', 'exactly', 'up to'),
            (9, 'The seat moves 2 meters.', 'meters', None),
            (12, 'Fold the backrest first, then stow the cushion.', 'backrest first', 'In a 2-door vehicle'),
            (12, 'Flip the seat cushion up.', 'four-door', 'stow the seat cushion'),
            (7, 'Deactivate Lane Change Assistant with the brake.', 'Lane Change', 'I/O'),
        ]
        for n, draft, forbidden, required in cases:
            with self.subTest(case=n, draft=draft):
                result = self.replay(n, draft)
                answer = result['answer'] or ''
                self.assertNotIn(forbidden, answer)
                if required:
                    self.assertIn(required, answer)
                    self.assertTrue(result['metrics']['claim_sources'])
                else:
                    self.assertIsNone(result['answer'])
