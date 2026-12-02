import json
import unittest
from pathlib import Path
import pymupdf
from ingest import clean, registry, VERSION

ROOT = Path(__file__).resolve().parent

class SourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.corpus=json.loads(max((ROOT/'results').glob('ingestion-*.json')).read_text(encoding='utf8'))
        assert cls.corpus['version']==VERSION
        cls.manuals=registry()

    def passages(self, prefix, n):
        m=next(m for m in self.manuals if m['manual_id'].startswith(prefix))
        with pymupdf.open(m['path']) as doc:
            self.pdf=clean(doc[n-1].get_text())
        units=[u for u in self.corpus['units'] if u['manual_id']==m['manual_id'] and u['pdf_page']==n]
        for u in units:
            self.assertEqual(u['pdf_pages'],[n])
            self.assertEqual(u['source_sha256'],m['sha256'])
        return units

    def test_orange(self):
        rows=self.passages('toyota',29)
        expected='Orange Traffic Jam Assist function has ended Hold the steering wheel.'
        self.assertIn(expected,self.pdf)
        self.assertTrue(any('Orange' in u['text'] and expected.split('Orange ')[1].replace(' Hold','; Action to be taken: Hold') in u['text'] for u in rows))

    def test_footnotes(self):
        import re
        rows=self.passages('ford_bronco',16)
        for u in rows:
            if u['kind']!='table':continue
            cell,_,notes=u['text'].partition(' Applicable marked footnotes: ')
            self.assertEqual(set(re.findall(r'\*+',cell)),set(re.findall(r'\*+',notes)))
            if notes:self.assertIn(notes,self.pdf)
        normal=[u for u in rows if u.get('headers',[None])[-2:]==['NORMAL','REAR ELD']]
        self.assertEqual(len(normal),2)
        for u in normal:
            self.assertIn('below 25 mph (40 km/h)',u['text'])
            self.assertIn('any speed in this mode when 4L is selected',u['text'])
            self.assertNotIn('Automatically engaged',u['text'])

    def test_heated_wheel(self):
        rows=self.passages('porsche',8)
        instruction='Press the button A in the central steering wheel spoke until a message appears briefly on the instrument cluster.'
        self.assertIn(instruction,self.pdf)
        self.assertTrue(any(instruction in u['text'] for u in rows))

    def test_brake(self):
        rows=self.passages('porsche',13)
        apply=next(u['text'] for u in rows if u['section']=='Applying the parking brake')
        release=next(u['text'] for u in rows if u['section']=='Manually releasing the parking brake')
        for phrase in ('Vehicle is stationary.', 'Press the P button.', 'gear P are illuminated'):
            self.assertIn(phrase,self.pdf)
            self.assertIn(phrase,apply)
            self.assertNotIn(phrase,release)
        for phrase in ('Ignition on.', 'Press the brake pedal.', 'warning light goes out.'):
            self.assertIn(phrase,self.pdf)
            self.assertIn(phrase,release)
            self.assertNotIn(phrase,apply)
