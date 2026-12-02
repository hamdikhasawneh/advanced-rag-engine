"""One shared MiniLM/BM25 index, RRF and document-aware cross-encoder shortlist."""
import collections,copy,json,re,time
import numpy as np
from sentence_transformers import SentenceTransformer,CrossEncoder
from rank_bm25 import BM25Okapi
from environment import ROOT,model_path
import legacy_rules
from routing import resolve
def words(text):return re.findall(r'\b\w+\b',text.casefold())
class SharedIndex:
    def __init__(self,corpus):
        started=time.perf_counter();self.corpus=corpus;self.units=corpus['units'];self.manuals=corpus['manuals'];self.cache=collections.OrderedDict()
        self.embedder=SentenceTransformer(model_path('sentence-transformers/all-MiniLM-L6-v2'),device='cpu',local_files_only=True)
        self.reranker=CrossEncoder(model_path('cross-encoder/ms-marco-MiniLM-L-6-v2'),device='cpu',local_files_only=True)
        text=[u['vehicle']+' | '+u['section']+': '+u['text'] for u in self.units]
        target=ROOT/'cache'/('vectors-'+corpus['corpus_sha256']+'.npy')
        if target.exists():
            self.vectors=np.load(target,allow_pickle=False)
            if self.vectors.shape!=(len(self.units),384):raise ValueError('Cached vector shape mismatch')
        else:
            self.vectors=self.embedder.encode(text,normalize_embeddings=True,convert_to_numpy=True,batch_size=32,show_progress_bar=False)
            with target.open('xb') as f:np.save(f,self.vectors,allow_pickle=False)
        self.bm25=BM25Okapi([words(t) for t in text])
        self.initialization_seconds=time.perf_counter()-started
    def retrieve(self,route):
        key=(self.corpus['corpus_sha256'],route['query'].casefold(),tuple(route['manual_ids']),route['comparison'])
        if key in self.cache:
            self.cache.move_to_end(key);v=copy.deepcopy(self.cache[key]);v['cache_hit']=True;return v
        started=time.perf_counter();q=route['query'];v=self.embedder.encode([q],normalize_embeddings=True,convert_to_numpy=True)[0]
        semantic=self.vectors@v;lexical=np.asarray(self.bm25.get_scores(words(q)));rrf=np.zeros(len(self.units))
        for scores in (semantic,lexical):
            order=np.argsort(scores)[::-1];rrf[order]+=1/(60+np.arange(1,len(order)+1))
        order=np.argsort(rrf)[::-1];scopes=route['manual_ids'];single=len(scopes)==1
        candidates=[]
        for doc in scopes:
            indices=[int(i) for i in order if self.units[i]['manual_id']==doc]
            # Restrict a clear named feature only within its own document.
            sections={self.units[i]['section'] for i in indices}
            hits=[s for s in sections if len(s)>5 and any(len(a)>=3 and re.search(r'(?<!\w)'+re.escape(a)+r'(?!\w)',q,re.I) for a in legacy_rules.section_aliases(s))]
            if single and len(hits)==1:
                canonical=lambda s:re.sub(r'^\d+\s+','',s).strip(' .:*').casefold()
                indices=[i for i in indices if canonical(self.units[i]['section'])==canonical(hits[0])]
            candidates.extend(indices[:12 if single else 4])
        if not candidates:return {'evidence':{},'searched_manuals':[m['manual_id'] for m in self.manuals],'seconds':time.perf_counter()-started}
        pairs=[(q,self.units[i]['vehicle']+' | '+self.units[i]['section']+': '+self.units[i]['text']) for i in candidates]
        scores=self.reranker.predict(pairs,batch_size=8,show_progress_bar=False)
        ranked=sorted(zip(candidates,map(float,scores)),key=lambda t:t[1],reverse=True)
        groups={}
        for doc in scopes:
            rows=[(i,s) for i,s in ranked if self.units[i]['manual_id']==doc]
            if not rows:continue
            # Absolute gate is only a shortlist heuristic; the selector still decides support.
            if not single and rows[0][1]<-5:continue
            kept=[]
            for i,s in rows:
                if s<rows[0][1]-3:continue
                u=self.units[i];tokens=set(words(u['text']))
                if any(u['pdf_page']==self.units[j]['pdf_page'] and len(tokens&set(words(self.units[j]['text'])))/max(1,len(tokens))>.9 for j,_ in kept):continue
                kept.append((i,s))
                if len(kept)>=(5 if single else 3):break
            groups[doc]=kept
        chosen=[];budget=0;limit=5000 if single else 6500;omitted=[]
        # Round-robin document coverage, then additional evidence. Never truncate a rule.
        ordered_docs=sorted(groups,key=lambda d:groups[d][0][1],reverse=True)
        for n in range(5 if single else 3):
            for doc in ordered_docs:
                if n>=len(groups[doc]):continue
                i,s=groups[doc][n];u=self.units[i]
                if len(chosen)>=(5 if single else 10) or budget+len(u['text'])>limit:
                    omitted.append(u['unit_id']);continue
                chosen.append(i);budget+=len(u['text'])
        result={'evidence':{'E'+str(n+1):copy.deepcopy(self.units[i]) for n,i in enumerate(chosen)},'searched_manuals':[m['manual_id'] for m in self.manuals],
            'candidate_scores':[{'unit_id':self.units[i]['unit_id'],'manual_id':self.units[i]['manual_id'],'score':s} for i,s in ranked],
            'budget_omissions':omitted,'seconds':time.perf_counter()-started,'cache_hit':False}
        self.cache[key]=copy.deepcopy(result)
        while len(self.cache)>128:self.cache.popitem(last=False)
        return result
