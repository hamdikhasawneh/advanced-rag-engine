import json,hashlib,pathlib,statistics
from pipeline import Pipeline
d=pathlib.Path('holdout')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
manifest=json.loads((d/'FREEZE_MANIFEST.json').read_text())
assert all(sha(pathlib.Path(k))==v for k,v in manifest.items())
p=Pipeline()
cases=json.loads((d/'key.json').read_text())
with (d/'results.jsonl').open('x',encoding='utf8') as f:
 for case in cases:
  r=p.ask(case['question'],[],persist=False)
  f.write(json.dumps(r,ensure_ascii=False)+'\n');f.flush()
  print(case['id'],r['status'],round(r['seconds'],2),flush=True)
