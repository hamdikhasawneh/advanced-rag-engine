"""Same NLI model and baseline policy, isolated by manual before validation."""
import re,time
import torch
from transformers import AutoTokenizer,AutoModelForSequenceClassification
from environment import model_path
import legacy_rules as legacy
from alignment import requested_parts, aligned_answer
def numbers(text):return set(re.findall(r'(?<!\w)\d+(?:\.\d+)?',text))

_LIST_MARKER = re.compile(r'(?m)^[ \t]*(\d+)[.)][ \t]+(?=[A-Za-z])')
_ACRONYM = re.compile(r'\b[A-Z]{2,6}\b')
_MEASURE = re.compile(
    r'(?<![\w.])(\d+(?:\.\d+)?)\s*'
    r'(km/h|mph|kph|rpm|seconds?|secs?|minutes?|mins?|degrees?|'
    r'met(?:ers?|res?)|centimet(?:ers?|res?)|inches|feet|foot|ft|cm|km|m|in(?=\s*(?:[.(]|$))|%)(?!\w)',
    re.I,
)
_UNITS = {
    'kph': 'km/h', 'second': 's', 'seconds': 's', 'sec': 's', 'secs': 's',
    'minute': 'min', 'minutes': 'min', 'mins': 'min',
    'foot': 'ft', 'feet': 'ft', 'inches': 'in', 'degrees': 'degree',
    'meter': 'm', 'meters': 'm', 'metre': 'm', 'metres': 'm',
    'centimeter': 'cm', 'centimeters': 'cm', 'centimetre': 'cm', 'centimetres': 'cm',
}


def _measurements(text):
    return {(value, _UNITS.get(unit.lower(), unit.lower())) for value, unit in _MEASURE.findall(text)}


def claim_text(text, manual):
    """Exclude formatting and the documented vehicle identity from claim guards."""
    markers = list(_LIST_MARKER.finditer(text))
    if len(markers) > 1 and [int(marker[1]) for marker in markers] == list(range(1, len(markers) + 1)):
        text = _LIST_MARKER.sub('', text)
    vehicle = re.escape(manual['vehicle'])
    year = manual.get('year')
    identity = vehicle
    if year:
        year = re.escape(str(year))
        # ADAS is part of the canonical BMW guide identifier, not a generic exemption.
        descriptor = r'(?:\s+(?:ADAS|Driver Assistance Guide))?' if manual['manual_id'] == 'bmw_adas_2024' else ''
        # A trailing year must end the label or introduce a guide name/predicate.
        # A unit or other quantity label immediately after it remains a claim.
        year_end = r"(?=\s*(?:$|[),;:!?]|\.(?!\d)|\b(?:assistance\s+manual|manual|guide|owner|quick|helps?|has|is|was|does|can|uses?|supports?|features?)\b))"
        identity = rf'(?:{vehicle}{descriptor}\s+\(?{year}\)?{year_end}|{year}\s+{vehicle}|{vehicle})'
    return re.sub(rf'(?<!\w){identity}(?!\w)', '', text, flags=re.I)


def check_source_ids(manual_id,ids,evidence):
    if not ids or len(ids)!=len(set(ids)):raise ValueError('Missing or duplicate source IDs')
    if any(i not in evidence or evidence[i]['manual_id']!=manual_id for i in ids):
        raise ValueError('Source ID is unknown or belongs to another manual')
    return [evidence[i] for i in ids]
class Verifier:
    def __init__(self,reranker,manuals):
        path=model_path('cross-encoder/nli-MiniLM2-L6-H768')
        self.tokenizer=AutoTokenizer.from_pretrained(path,local_files_only=True)
        self.model=AutoModelForSequenceClassification.from_pretrained(path,local_files_only=True).eval()
        self.reranker=reranker;self.manuals=manuals
    def verify(self,manual_id,draft,ids,evidence,query):
        started=time.perf_counter();used=check_source_ids(manual_id,ids,evidence);metrics={}
        if any(m['manual_id']!=manual_id and any(re.search(r'(?<!\w)'+re.escape(a)+r'(?!\w)',draft,re.I) for a in m['aliases']) for m in self.manuals):
            return {'answer':None,'reason':'Draft names a different manual/vehicle','seconds':time.perf_counter()-started}
        if '[unreadable' in draft or re.search(r'/\s*button',draft):
            return {'answer':None,'reason':'Image-dependent control symbol is unavailable as text','seconds':time.perf_counter()-started}
        if re.search(r'which button|what button|what.*icon|look like|where.*(?:button|control)',query,re.I) and any(u['image_dependent'] for u in used):
            return {'answer':None,'reason':'Requested control identification depends on an unextracted image','seconds':time.perf_counter()-started}
        # Synthetic page keys are internal source identities, not displayed page numbers.
        local=[]
        for n,u in enumerate(used,1):
            local.append(dict(page=n,text=u['text']))
        legacy.page_sections={n:u['section'] for n,u in enumerate(used,1)}
        legacy.nli_model=self.model;legacy.nli_tokenizer=self.tokenizer
        source=' '.join(u['section']+': '+u['text'] for u in used)
        manual = next(m for m in self.manuals if m['manual_id'] == manual_id)
        checked_draft = claim_text(draft, manual)
        if not numbers(checked_draft) <= numbers(source):
            return {'answer':None,'reason':'Draft includes numbers absent from this manual evidence','seconds':time.perf_counter()-started}
        if not _measurements(checked_draft) <= _measurements(source):
            return {'answer':None,'reason':'Draft includes a measurement or unit absent from this manual evidence','seconds':time.perf_counter()-started}
        # Catch unsupported technical-name substitutions such as LKA for source LTA.
        acronyms=set(_ACRONYM.findall(checked_draft))
        aliases=' '.join(a for u in used for a in legacy.section_aliases(u['section']))
        allowed=set(re.findall(r'\b[A-Z]{2,6}\b',source+' '+aliases))|{'PDF', manual['vehicle'].split()[0].upper()}
        if acronyms-allowed:
            return {'answer':None,'reason':'Unestablished technical acronym: '+', '.join(sorted(acronyms-allowed)),'seconds':time.perf_counter()-started}
        parts = requested_parts(query)
        final=legacy.validate_synthesis(draft,local,metrics,query)
        if parts and not (metrics.get('source_claim_group') or metrics.get('answer_specific_recovery') or metrics.get('comparison_source_excerpt')):
            recovery = aligned_answer(query, draft, used, parts)
            if recovery:
                final, page, mappings = recovery
                metrics.update(requested_parts=parts, support_pages=[page], claim_sources=mappings)
            elif parts == ['procedure'] and any(not row['accepted'] for row in metrics.get('sentence_validation', [])):
                final = None
        if not final:return {'answer':None,'metrics':metrics,'reason':'No grounded answer','seconds':time.perf_counter()-started}
        # A fallback that removes the requested numerical fact must not appear complete.
        required_numbers = numbers(checked_draft)
        if metrics.get("recovered_speed_thresholds"):
            required_numbers = {value for value, unit in _measurements(checked_draft) if unit in {"mph", "km/h"}}
        if re.search(r'\b(?:range|width|speed|thresholds?|how many|how much|position)\b',query,re.I) and not required_numbers <= numbers(claim_text(final, manual)):
            return {'answer':None,'metrics':metrics,'reason':'Verification removed requested numerical detail','seconds':time.perf_counter()-started}
        if any('*' in u['section'] and 'if equipped' in u['text'].lower() for u in used) and not re.search(r'if (?:equipped|installed)|where fitted',final,re.I):
            return {'answer':None,'metrics':metrics,'reason':'Equipment-qualified feature lost its qualifier','seconds':time.perf_counter()-started}
        refs=[]
        for n in metrics.get('support_pages',[]):
            if type(n)!=int or not 1<=n<=len(used):raise ValueError('Invalid verifier source reference')
            u=used[n-1]
            refs.append({'manual_id':manual_id,'manual_name':u['manual_name'],'unit_id':u['unit_id'],'pdf_pages':u['pdf_pages']})
        if not refs:raise ValueError('No verified citation provenance')
        return {'answer':final,'source_excerpt':metrics.get('comparison_source_excerpt',False),'citations':refs,'metrics':metrics,'seconds':time.perf_counter()-started,
                'quality_note':'Passed automated verification; not independent accuracy certification.'}
