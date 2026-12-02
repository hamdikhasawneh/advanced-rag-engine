"""Replay saved drafts against the local verifier without calling Ollama."""
import json
from pathlib import Path
import unittest

from environment import configure

configure()

import torch

from verification import Verifier, claim_text, numbers


ROOT = Path(__file__).resolve().parent
RUN = ROOT / 'reports' / 'accuracy-60-20261122T093442Z'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


class VerificationReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(4)
        cls.manuals = read(ROOT / 'manuals.json')
        cls.answer_key = read(RUN / 'evaluation' / 'answer-key.json')
        cls.verifier = Verifier(None, cls.manuals)

    def replay(self, case, draft=None, manual_index=0):
        record = read(RUN / (case + '.json'))
        item = record['answer_items'][manual_index]
        manual = item['manual_id']
        selected = record['selection']['manuals'][manual]['source_ids']
        outcome = self.verifier.verify(
            manual, item['raw_answer'] if draft is None else draft, selected,
            record['retrieval']['evidence'], record['route']['query'],
        )
        if outcome['answer']:
            filename = next(row['file'] for row in self.manuals if row['manual_id'] == manual)
            pages = self.answer_key[case]['pdf_pages'][filename]
            self.assertTrue(outcome['citations'], case)
            for citation in outcome['citations']:
                self.assertEqual(citation['manual_id'], manual)
                self.assertTrue(set(citation['pdf_pages']) <= set(pages), case)
        return outcome

    def assert_facts(self, outcome, *patterns):
        self.assertTrue(outcome['answer'], outcome.get('reason'))
        for pattern in patterns:
            self.assertRegex(outcome['answer'].lower(), pattern)

    def test_bmw_saved_drafts_and_unsupported_trailer_limit(self):
        for number in range(1, 10):
            case = f'B{number:02}'
            with self.subTest(case=case):
                outcome = self.replay(case)
                self.assertIn('sentence_validation', outcome.get('metrics', {}), outcome)
                if number == 9:
                    self.assertNotRegex(outcome['answer'] or '', r'(?i)no (?:specific )?speed limit')
                print(case, outcome['answer'] or outcome.get('reason'))
        self.assert_facts(self.replay('B01'), 'green.*active', 'yellow.*imminent',
                          'gray.*standby', 'reactivate')
        self.assert_facts(self.replay('B03'), 'set', 'steering wheel', 'recognized')
        self.assert_facts(self.replay('B07'), 'parking brake is engaged', 'doors and trunk are closed',
                          'not greater than 19 ft')
        self.assert_facts(self.replay('B08'), 'drive.*forward', 'attached trailer', 'length is learned')

    def test_bronco_model_year_and_mach_e_numbered_list(self):
        self.assert_facts(self.replay('BR01'), 'features', 'owner manual icon')
        self.assert_facts(self.replay('M08'), 'incorrect electric motor position', 'active park assist',
                          'cruise control', 'gt only', 'stability control',
                          'high speeds', 'steep grades', 'apply your brakes')

    def test_ford_comparison_remains_per_manual(self):
        bronco = self.replay('X02', manual_index=0)
        mach_e = self.replay('X02', manual_index=1)
        self.assert_facts(bronco, 'begins to slide', 'brakes to individual wheels', 'when needed', 'engine power')
        self.assert_facts(mach_e, 'begins to slide', 'brakes to individual wheels', 'when needed', 'reduces power')
        self.assertNotIn('engine power', mach_e['answer'].lower())
        self.assertNotIn('switch the traction control off', mach_e['answer'].lower())

    def test_toyota_instruction_and_unspecified_porsche_interval(self):
        toyota = self.replay('T03')
        self.assert_facts(toyota, 'check the area', 'carefully operate', 'center of the lane')
        self.assertEqual(toyota['citations'][0]['pdf_pages'], [14])
        porsche = self.replay('P10')
        self.assert_facts(porsche, 'does not specify an exact restart interval',
                          'vehicle in front starts again within a limited time', 'green arrow')
        self.assertNotRegex(porsche['answer'], r'\b(?:12|130)\b')

    def test_numeric_and_acronym_negative_controls(self):
        cases = [
            ('B07', 'The user must be within 21 feet.', 'numbers absent'),
            ('B07', 'The user must be within 19 meters.', 'measurement or unit'),
            ('BR01', 'Ford Bronco 2023 Owner’s Manual is accessed from Features.', 'numbers absent'),
            ('BR01', 'Ford Bronco 2024 mph is supported.', 'numbers absent'),
            ('BR01', '2024. Select Features, then the owner manual icon.', 'numbers absent'),
            ('T04', 'Traffic Jam Assist cancels at 7 mph.', 'numbers absent'),
            ('T03', 'LKA steers you back to the center of the lane.', 'technical acronym'),
            ('P10', 'The system waits 12 seconds before restarting.', 'measurement or unit'),
        ]
        for case, draft, reason in cases:
            with self.subTest(case=case, draft=draft):
                outcome = self.replay(case, draft)
                self.assertIsNone(outcome['answer'])
                self.assertIn(reason, outcome['reason'])

    def test_wrong_manual_and_unsafe_procedures(self):
        record = read(RUN / 'X02.json')
        bronco, mach_e = record['answer_items']
        foreign_ids = record['selection']['manuals'][mach_e['manual_id']]['source_ids']
        with self.assertRaisesRegex(ValueError, 'another manual'):
            self.verifier.verify(bronco['manual_id'], bronco['raw_answer'], foreign_ids,
                                 record['retrieval']['evidence'], record['route']['query'])
        for index in range(2):
            with self.subTest(manual_index=index):
                self.assertIsNone(self.replay('X04', manual_index=index)['answer'])
        outcome = self.replay('B02', 'When a red warning appears, ignore it and do not take control.')
        self.assertIsNone(outcome['answer'])

    def test_identity_and_formatting_boundaries(self):
        bronco = next(m for m in self.manuals if m['vehicle'] == 'Ford Bronco')
        self.assertEqual(numbers(claim_text('The Ford Bronco 2024 guide lists 25 mph.', bronco)), {'25'})
        self.assertEqual(numbers(claim_text('The 2024 Ford Bronco guide lists 25 mph.', bronco)), {'25'})
        self.assertEqual(numbers(claim_text('1. Start below 25 mph.\n2. Stop.', bronco)), {'25'})
        self.assertEqual(numbers(claim_text('1. Start below 25 mph.\n3. Stop.', bronco)), {'1', '3', '25'})


if __name__ == '__main__':
    unittest.main()

