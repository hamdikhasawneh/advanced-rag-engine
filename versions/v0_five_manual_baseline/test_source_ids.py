"""Exercise source ownership through the normal request path without inference."""
import json
import unittest
from collections import OrderedDict
from pathlib import Path
from unittest.mock import Mock

from pipeline import Pipeline


ROOT = Path(__file__).resolve().parent
BRONCO = 'ford_bronco_2024'
MACHE = 'ford_mustang_mache_2024'


class ComparisonReferences(unittest.TestCase):
    def run_case(self, selection, drafts):
        case = json.loads((ROOT / 'reports/holdout20/17.json').read_text(encoding='utf8'))
        pipe = Pipeline.__new__(Pipeline)
        pipe.manuals = json.loads((ROOT / 'manuals.json').read_text(encoding='utf8'))
        pipe.corpus = {'corpus_sha256': case['corpus_sha256']}
        pipe.model_record = {'digest': case['model_digest']}
        pipe.prompt_hash, pipe.options, pipe.cache = 'test', {}, OrderedDict()
        pipe.index = Mock()
        pipe.index.retrieve.return_value = case['retrieval']
        pipe.call = Mock(side_effect=[{'manuals': selection}, {'answers': drafts}])
        pipe.verifier = Mock()
        pipe.verifier.verify.return_value = {'answer': 'Fixture answer', 'citations': [{'pdf_pages': [8]}]}
        result = pipe._ask(case['question'], [], lambda: False, False)
        schema = pipe.call.call_args_list[0].args[3]['properties']['manuals']['properties']
        for doc, entry in schema.items():
            expected = [key for key, unit in case['retrieval']['evidence'].items() if unit['manual_id'] == doc]
            self.assertEqual(entry['properties']['source_ids']['items']['enum'], expected)
        return result, pipe

    @staticmethod
    def pick(ids):
        return {'reason': 'test', 'supported': True, 'source_ids': ids}

    @staticmethod
    def draft(ids):
        return {'answer': 'Fixture draft', 'source_ids': ids}

    def assert_partial(self, result, pipe, stage):
        self.assertEqual(result['status'], 'partial_coverage', result)
        self.assertIn(BRONCO, result['source_errors'][stage])
        self.assertIn('No supported answer was established for: Ford Bronco', result['answer'])
        self.assertEqual([item['manual_id'] for item in result['answer_items']], [MACHE])
        self.assertEqual(pipe.verifier.verify.call_count, 1)
        self.assertEqual(pipe.verifier.verify.call_args.args[0], MACHE)

    def test_saved_q17(self):
        case = json.loads((ROOT / 'reports/holdout20/17.json').read_text(encoding='utf8'))
        result, pipe = self.run_case(case['selection']['manuals'], {MACHE: self.draft(['E2'])})
        self.assert_partial(result, pipe, 'selection')
        self.assertEqual(set(pipe.call.call_args.args[3]['properties']['answers']['properties']), {MACHE})

    def test_invalid_source_lists(self):
        for stage in ['selection', 'generation']:
            for field in [{}, {'source_ids': []}, {'source_ids': 'E1'}, {'source_ids': ['E1','E1']},
                          {'source_ids': ['E999']}, {'source_ids': ['E2']}, {'source_ids': [None]}]:
                with self.subTest(stage=stage, field=field):
                    selection = {BRONCO: self.pick(['E1']), MACHE: self.pick(['E2'])}
                    drafts = {MACHE: self.draft(['E2'])}
                    if stage == 'selection':
                        selection[BRONCO] = dict(field, supported=True, reason='test')
                    else:
                        drafts[BRONCO] = dict(field, answer='test')
                    self.assert_partial(*self.run_case(selection, drafts), stage)

    def test_valid_and_unselected_same_manual(self):
        selection = {BRONCO: self.pick(['E1']), MACHE: self.pick(['E2'])}
        drafts = {BRONCO: self.draft(['E1']), MACHE: self.draft(['E2'])}
        result, pipe = self.run_case(selection, drafts)
        self.assertEqual(result['status'], 'verified')
        self.assertEqual(pipe.verifier.verify.call_count, 2)
        drafts[BRONCO] = self.draft(['E3'])
        self.assert_partial(*self.run_case(selection, drafts), 'generation')

    def test_no_valid_side(self):
        result, pipe = self.run_case({BRONCO: self.pick(['E2']), MACHE: self.pick(['E1'])}, {})
        self.assertEqual(result['status'], 'insufficient_evidence')
        self.assertEqual(pipe.call.call_count, 1)
        pipe.verifier.verify.assert_not_called()

    def test_missing_manual_entry(self):
        for stage in ('selection', 'generation'):
            with self.subTest(stage=stage):
                selection = {MACHE: self.pick(['E2'])}
                if stage == 'generation':
                    selection[BRONCO] = self.pick(['E1'])
                result, pipe = self.run_case(selection, {MACHE: self.draft(['E2'])})
                self.assert_partial(result, pipe, stage)
                self.assertEqual(result['source_errors'][stage][BRONCO], 'Missing manual entry')

    def test_generation_input_excludes_rejected_selection(self):
        selection = {BRONCO: self.pick(['E1', 'E999']), MACHE: self.pick(['E2'])}
        result, pipe = self.run_case(selection, {MACHE: self.draft(['E2'])})
        self.assert_partial(result, pipe, 'selection')
        facts = pipe.call.call_args.args[2].split('MANUAL FACTS:', 1)[1]
        self.assertIn('[E2]', facts)
        self.assertNotIn('[E1]', facts)
        self.assertNotIn('E999', facts)
        self.assertNotIn(BRONCO, facts)
