"""Model-free tests of the routing function used by the Qwen pipeline."""
import json
from pathlib import Path
import unittest

from routing import resolve


MANUALS = json.loads(Path(__file__).with_name('manuals.json').read_text(encoding='utf-8'))
TOYOTA, BMW, BRONCO, MACH_E, PORSCHE = ALL = tuple(m['manual_id'] for m in MANUALS)


class RoutingTests(unittest.TestCase):
    def assert_scope(self, question, *expected, history=()):
        route = resolve(question, history, MANUALS)
        self.assertEqual(route['manual_ids'], list(expected), question)
        return route

    def test_single_models_and_aliases(self):
        for question, manual in [
            ('How does Toyota Land Cruiser Lane Tracing Assist work?', TOYOTA),
            ('How does BMW Trailer Assistant work?', BMW),
            ('Which GOAT modes does the Ford Bronco have?', BRONCO),
            ('In Bronco SPORT mode, what is the differential speed limit?', BRONCO),
            ('How do I open apps on a Ford Mustang Mach-E GT?', MACH_E),
            ('How do I turn on the Cayenne wipers?', PORSCHE),
        ]:
            with self.subTest(question=question):
                self.assert_scope(question, manual)

    def test_comparisons(self):
        self.assertTrue(self.assert_scope(
            'Compare traction control in the Bronco and Mustang Mach-E.', BRONCO, MACH_E,
        )['comparison'])
        for question in [
            'Compare Porsche with all other vehicles.',
            'Compare all five manuals.',
            'How does braking work in every car?',
        ]:
            with self.subTest(question=question):
                self.assertTrue(self.assert_scope(question, *ALL)['comparison'])

    def test_brand_only(self):
        self.assert_scope('How do Ford vehicles handle traction control?', BRONCO, MACH_E)
        self.assert_scope('Compare Ford with Porsche.', BRONCO, MACH_E, PORSCHE)
        self.assert_scope('What does Toyota say about lane width?', TOYOTA)

    def test_unsupported_and_ambiguous_models(self):
        self.assert_scope('Does the Ford Mustang GT support BlueCruise?')
        self.assert_scope('What is the towing capacity of the Ford F-150?')
        self.assert_scope('What is the towing capacity of the Ford Bronco Sport?')
        self.assert_scope('How does lane assist work in the Mustang?')
        self.assert_scope('How does lane assist work in the Honda Civic?', *ALL)

    def test_exclusions(self):
        self.assert_scope('Compare the vehicles except Porsche.', TOYOTA, BMW, BRONCO, MACH_E)
        self.assert_scope('Compare all vehicles except Porsche and Ford.', TOYOTA, BMW)
        self.assert_scope('Compare BMW and Bronco, not Porsche.', BMW, BRONCO)
        self.assert_scope('Tell me about BMW instead of Porsche.', BMW)
        self.assert_scope('How does Ford work, excluding the Bronco?', MACH_E)
        self.assert_scope('What does Porsche do when the system is not active?', PORSCHE)

    def test_follow_up_chain_and_vehicle_switch(self):
        history = [{'role': 'user', 'content': 'Explain Toyota Traffic Jam Assist.'}]
        for question in ('What if I accelerate?', 'And if I brake?', 'When does it resume?'):
            route = self.assert_scope(question, TOYOTA, history=history)
            self.assertIn('Traffic Jam Assist', route['query'])
            history.extend([{'role': 'user', 'content': question},
                            {'role': 'assistant', 'content': '**BMW** unrelated assistant text'}])
        question = 'What about automatic wiping on Porsche?'
        route = self.assert_scope(question, PORSCHE, history=history)
        self.assertNotIn('Traffic Jam Assist', route['query'])
        history.append({'role': 'user', 'content': question})
        route = self.assert_scope('How do I turn it off?', PORSCHE, history=history)
        self.assertIn('automatic wiping', route['query'])
        self.assertNotIn('Toyota', route['query'])
        self.assert_scope('Compare all five vehicles.', *ALL, history=history)

    def test_short_vehicle_switch_preserves_topic(self):
        history = [{'role': 'user', 'content': 'How do wipers work on the Bronco?'}]
        switch = 'What about the Porsche?'
        route = self.assert_scope(switch, PORSCHE, history=history)
        self.assertIn('wipers', route['query'])
        self.assertNotIn('Bronco', route['query'])
        history.append({'role': 'user', 'content': switch})
        route = self.assert_scope('How do I turn them off?', PORSCHE, history=history)
        self.assertIn('wipers', route['query'])

    def test_new_topic_does_not_inherit_old_vehicle(self):
        history = [{'role': 'user', 'content': 'What does BMW say about Trailer Assistant?'}]
        question = 'How do heated seats work?'
        self.assert_scope(question, *ALL, history=history)
        history.append({'role': 'user', 'content': question})
        route = self.assert_scope('When do they switch off?', *ALL, history=history)
        self.assertNotIn('BMW', route['query'])

    def test_missing_information_does_not_change_scope(self):
        self.assert_scope('How do I deploy the satellite on the Porsche Cayenne?', PORSCHE)
        self.assert_scope('How do I deploy the satellite?', *ALL)


if __name__ == '__main__':
    unittest.main()
