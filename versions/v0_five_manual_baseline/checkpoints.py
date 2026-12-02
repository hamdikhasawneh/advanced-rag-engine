"""Bounded staged validation. Never launches or controls existing applications."""
from environment import configure,ROOT
configure()
import argparse,datetime,json,pathlib,time,traceback,hashlib,re
def save(name,data):
    path=ROOT/'reports'/(name+'-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    with path.open('x',encoding='utf-8') as f:json.dump(data,f,ensure_ascii=False,indent=2)
    print(json.dumps({'report':str(path),'checks':data.get('checks',[]),'cases':len(data.get('cases',[]))}),flush=True)
def stage1(rebuild):
    from ingest import ingest
    if rebuild:
        data=ingest()
        path=ROOT/'results'/('ingestion-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
        with path.open('x',encoding='utf-8') as f:json.dump(data,f,ensure_ascii=False,indent=2)
    else:data=json.loads(sorted((ROOT/'results').glob('ingestion-*.json'))[-1].read_text(encoding='utf-8'))
    checks=[]
    def check(name,ok):checks.append({'name':name,'passed':bool(ok)})
    def rows(prefix,page):return [u for u in data['units'] if u['manual_id'].startswith(prefix) and u['pdf_page']==page]
    check('five stable unique manual IDs',len({m['manual_id'] for m in data['manuals']})==5)
    check('all units retain document/page/section identity',all(u['manual_id'] and u['section'] and u['pdf_pages'] and u['unit_id'] for u in data['units']))
    check('unit IDs are unique',len({u['unit_id'] for u in data['units']})==len(data['units']))
    toy=[u for u in data['units'] if u['kind']=='toyota_original'];check('179 original Toyota units preserved',len(toy)==179)
    p=rows('porsche',11)
    check('Porsche automatic wiping retains position 1',any('Automatic front wiping' in u['text'] and 'position 1' in u['text'] for u in p))
    check('Porsche spraying retains position 5 in same unit',any('Spraying and wiping' in u['text'] and 'position 5' in u['text'] for u in p))
    check('Porsche front wiping retains positions 2/3/4',any(all('position '+n in u['text'] for n in ['2','3','4']) for u in p))
    b=rows('ford_bronco',8)
    check('Bronco feature order is column 0 then 1 then 2', [u.get('column') for u in b]==sorted(u.get('column') for u in b))
    check('Bronco stabilizer paragraph excludes other columns',any('STABILIZER' in u['section'] and 'stabilizer' in u['text'] and 'touchscreen' not in u['text'] and 'G.O.A.T.' not in u['text'] for u in b))
    check('Bronco owner manual instruction complete',any('OWNER' in u['section'] and 'Select Features' in u['text'] and 'Manual on the touchscreen.' in u['text'] for u in b))
    check('Bronco short window instruction preserved',any('WINDOW' in u['section'] and 'Lift the control to close.' in u['text'] for u in b))
    check('Bronco equipment qualifier retained',any('TRAIL TURN' in u['section'] and 'If equipped' in u['text'] for u in b))
    t=rows('ford_bronco',16)
    check('Bronco part-time SPORT row retains proper modes',any(u['kind']=='table' and 'PART TIME' in u['text'] and 'SPORT' in u['text'] and '2H 4H' in u['text'] and '4A' not in u['text'] for u in t))
    check('Bronco advanced SPORT row distinguishes 4A',any(u['kind']=='table' and 'ADVANCED 4X4' in u['text'] and 'SPORT' in u['text'] and '2H 4A 4H' in u['text'] for u in t))
    check('Bronco marked NORMAL footnote retained',any(u['kind']=='table' and 'NORMAL' in u['text'] and '* Rear ELD' in u['text'] and '25 mph (40 km/h)' in u['text'] for u in t))
    m=rows('ford_mustang',9)
    check('Mustang app launcher text has its own heading',any(u['section']=='APP LAUNCHER' and 'Press to see a list of apps.' in u['text'] for u in m))
    check('Mustang settings instruction preserved',any(u['section']=='SETTINGS' and 'Press to access settings' in u['text'] for u in m))
    check('Mustang audio knob note preserved',any('CLIMATE AREA' in u['section'] and 'audio volume knob' in u['text'] for u in m))
    check('BMW missing icon explicitly flagged',any(u['image_dependent'] and 'button' in u['text'] for u in rows('bmw',26)))
    report={'stage':1,'corpus_sha256':data['corpus_sha256'],'checks':checks,'summary':data['summary'],'limitations':['No OCR/vision; diagram locations and missing symbols remain unavailable.','Layout heuristics tested on targeted pages, not every extracted statement.']}
    save('stage1',report)
    if not all(c['passed'] for c in checks):raise RuntimeError('Stage 1 checks failed')
def stage2():
    from pipeline import Pipeline
    from verification import check_source_ids
    p=Pipeline();checks=[];cases=[]
    tests=[
      ('How do I activate automatic front wiping on the Porsche Cayenne?','porsche_cayenne_quickstart',11),
      ('How do I open apps on the Mustang Mach-E center display?','ford_mustang_mache_2024',9),
      ('What does the stabilizer bar disconnect do on the Bronco?','ford_bronco_2024',8),
      ('In Bronco SPORT mode, what is the rear electronic locking differential speed limit?','ford_bronco_2024',16),
      ('What are the prerequisites for BMW Trailer Assistant?','bmw_adas_2024',26),
      ('What lane width is specified for Toyota Land Cruiser Lane Tracing Assist?','toyota_land_cruiser_2027_assistance',15),
      ('What if I press the accelerator pedal during Toyota Traffic Jam Assist?','toyota_land_cruiser_2027_assistance',28),
      ('Compare traction control in the Bronco and Mustang Mach-E.',None,None)]
    from retrieval import resolve
    for q,doc,page in tests:
        route=resolve(q,[],p.manuals);r=p.index.retrieve(route);cases.append({'question':q,'route':route,'retrieval':r})
        if doc:ok=any(u['manual_id']==doc and u['pdf_page']==page for u in r['evidence'].values())
        else:ok={'ford_bronco_2024','ford_mustang_mache_2024'}<={u['manual_id'] for u in r['evidence'].values()}
        checks.append({'name':q,'passed':ok})
        checks.append({'name':'all manuals scored: '+q,'passed':len(r['searched_manuals'])==5})
        print(json.dumps({'retrieval':q,'passed':ok,'pages':[(u['vehicle'],u['pdf_page']) for u in r['evidence'].values()]}),flush=True)
    evidence={'E1':next(u for u in p.corpus['units'] if u['manual_id']=='porsche_cayenne_quickstart')}
    try:check_source_ids('toyota_land_cruiser_2027_assistance',['E1'],evidence);ok=False
    except ValueError:ok=True
    checks.append({'name':'cross-manual source-ID rejection','passed':ok})
    # Replay recorded Qwen drafts, not new original-app inference.
    baseline=json.loads((ROOT.parent/'granite_experiment/granite_rag_baseline/BENCHMARK_RESULTS.json').read_text(encoding='utf-8'))
    replays=[]
    for row in baseline['per_question']:
        if row['configuration']!='Q' or row['case_id'] not in ['R02','K04','N19','N28']:continue
        original=row['final_result']['evidence'];e={}
        for n,c in enumerate(original,1):
            matched=next(u for u in p.corpus['units'] if u['manual_id']=='toyota_land_cruiser_2027_assistance' and u['pdf_page']==c['page'] and u['text']==c['text'])
            e['E'+str(n)]=matched
        result=p.verifier.verify('toyota_land_cruiser_2027_assistance',row['raw_draft'],list(e),e,row['metrics']['resolved_query'])
        expected=row['final_result']['answer'].split('\n\n**Sources:**')[0]
        ok=result['answer']==expected if row['case_id']!='K04' else bool(result['answer'] and re.search(r'10 to 13 (?:ft\.|feet)',result['answer']) and re.search(r'3 to 4 (?:m\b|meters)',result['answer']))
        checks.append({'name':'Toyota saved draft replay '+row['case_id'],'passed':ok})
        replays.append({'case_id':row['case_id'],'prior_final':expected,'new_verification':result})
    save('stage2-3',{'checks':checks,'cases':cases,'toyota_replays':replays,'initialization_seconds':p.initialization_seconds})
    if not all(c['passed'] for c in checks):raise RuntimeError('Retrieval or replay checks failed; inspect before answer tests')
def answers():
    from pipeline import Pipeline
    p=Pipeline();cases=[]
    questions=[
      'What happens if I press the accelerator pedal during Toyota Land Cruiser Traffic Jam Assist?',
      'What lane width is specified for Toyota Land Cruiser Lane Tracing Assist?',
      'How do I activate automatic front wiping on the Porsche Cayenne?',
      'Compare traction control in the Bronco and Mustang Mach-E.',
      'Which button activates BMW Trailer Assistant?']
    for q in questions:
        r=p.ask(q);cases.append(r);print(json.dumps({'question':q,'status':r['status'],'seconds':r['seconds'],'answer':r['answer'],'record':r['record_path']}),flush=True)
    # One reuse request verifies no new inference and identical final output.
    cached=p.ask(questions[0]);checks=[{'name':'answer cache returns identical answer without inference','passed':cached['cache_hit'] and not cached['inference_calls'] and cached['answer']==cases[0]['answer']}]
    save('stage4-small-answers',{'checks':checks,'cases':cases,'cache_case':cached,'quality_note':'Raw/final outputs require source review. No statistical significance or broad accuracy claim.'})
def integrity():
    baseline=json.loads((ROOT/'reports/preservation_baseline.json').read_text(encoding='utf-8'))['protected_files']
    differences=[name for name,h in baseline.items() if not (ROOT.parent/name).is_file() or hashlib.sha256((ROOT.parent/name).read_bytes()).hexdigest()!=h]
    save('integrity',{'checks':[{'name':'existing source/report files unchanged','passed':not differences}],'checked':len(baseline),'differences':differences})
def ui_checks():
    from app import build_ui
    class Fake:
        def __init__(self):self.calls=[]
        def ask(self,q,history=None,cancelled=None):
            self.calls.append((q,history));return {'answer':'Checked <answer>\n\n**Sources:** Example manual - PDF page 1'}
    class Request:session_hash='checkpoint-session'
    fake=Fake();ui=build_ui(fake);config=ui.get_config_file();checks=[]
    ids={c['props'].get('elem_id') for c in config['components']}
    checks.append({'name':'original floating UI elements retained','passed':{'premium-widget','premium-chat','premium-input-row','premium-launcher'}<=ids})
    funcs={f.fn.__name__:f.fn for f in ui.fns.values() if f.fn}
    response=list(funcs['respond']('Example question',[],Request()))
    checks.append({'name':'backend called once and final answer escaped','passed':len(fake.calls)==1 and '&lt;answer&gt;' in response[-1][1][-1]['content']})
    checks.append({'name':'reset clears conversation','passed':funcs['reset'](Request())[1]==[]})
    checks.append({'name':'minimize and open toggle','passed':funcs['toggle'](False)[0] is True and funcs['toggle'](True)[0] is False})
    save('ui-checks',{'checks':checks,'inference_performed':False})
    if not all(c['passed'] for c in checks):raise RuntimeError('UI checks failed')

def repair_answers(case):
    from pipeline import Pipeline
    previous=json.loads(sorted((ROOT/'reports').glob('stage4-small-answers-*.json'))[-1].read_text(encoding='utf-8'))
    p=Pipeline();cases=[]
    chosen=[previous['cases'][int(i)] for i in case.split(',')]
    for old in chosen:
        result=p.ask(old['question']);result['supersedes_question_record']=old.get('record_path')
        cases.append(result);print(json.dumps({'question':result['question'],'status':result['status'],'answer':result['answer'],'seconds':result['seconds'],'record':result['record_path']}),flush=True)
    successful=next((r for r in cases if r['status'] in ('verified','partial_coverage')),None)
    checks=[]
    if successful:
        cached=p.ask(successful['question'])
        checks.append({'name':'successful answer cache returns identical output without inference','passed':cached['cache_hit'] and not cached['inference_calls'] and cached['answer']==successful['answer']})
    save('stage4-targeted-repair',{'cases':cases,'checks':checks,'changed':'reason-first selection and explicit comparison support policy'})

def final_replays():
    from pipeline import Pipeline
    p=Pipeline();checks=[];cases=[]
    files=sorted((ROOT/'results').glob('question-*.json'))
    by_question={}
    for file in files:
        r=json.loads(file.read_text(encoding='utf-8'))
        if r.get('raw_generation') and isinstance(r['raw_generation'].get('answers'),dict):by_question[r['question']]=(file,r)
    for question,(file,r) in by_question.items():
        outcomes={}
        for doc,item in r['raw_generation']['answers'].items():
            ids=r['selection']['manuals'][doc]['source_ids']
            outcomes[doc]=p.verifier.verify(doc,item['answer'],ids,r['retrieval']['evidence'],r['route']['query'])
        cases.append({'question':question,'replayed_record':str(file),'outcomes':outcomes})
        checks.append({'name':'saved final draft remains answerable: '+question,'passed':all(x['answer'] for x in outcomes.values())})
        if question.startswith('Compare'):
            m=outcomes['ford_mustang_mache_2024']
            checks.append({'name':'Mach-E comparison excerpt preserves function and mud/snow condition','passed':m.get('source_excerpt') and 'wheel spin' in m['answer'] and 'mud or snow' in m['answer']})
    unit=next(u for u in p.corpus['units'] if u['manual_id']=='bmw_adas_2024' and u['image_dependent'])
    guarded=p.verifier.verify(unit['manual_id'],'Press the parking button.',['E1'],{'E1':unit},'Which button activates BMW Trailer Assistant?')
    checks.append({'name':'BMW missing symbol blocks guessed button identity','passed':guarded['answer'] is None and 'image' in guarded['reason']})
    short=next(u for u in p.corpus['units'] if u['manual_id']=='porsche_cayenne_quickstart' and u['pdf_page']==11 and 'Rear wiping (intermittent wiping)' in u['text'])
    short_result=p.verifier.verify(short['manual_id'],'Press the A button.',['E1'],{'E1':short},'How do I activate rear intermittent wiping on the Porsche Cayenne?')
    checks.append({'name':'short Porsche button instruction survives verification','passed':bool(short_result['answer'] and 'A button' in short_result['answer'])})
    save('final-saved-draft-replays',{'checks':checks,'cases':cases,'image_guard':guarded,'short_instruction':short_result,'new_llm_inference':False})
    if not all(c['passed'] for c in checks):raise RuntimeError('Final saved-draft checks failed')

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('stage',choices=['ingest','retrieval','answers','integrity','ui','repair','final_replays']);ap.add_argument('--rebuild',action='store_true');ap.add_argument('--cases',default='0');a=ap.parse_args()
    if a.stage=='ingest':stage1(a.rebuild)
    elif a.stage=='retrieval':stage2()
    elif a.stage=='answers':answers()
    elif a.stage=='ui':ui_checks()
    elif a.stage=='repair':repair_answers(a.cases)
    elif a.stage=='final_replays':final_replays()
    else:integrity()
