"""Local semantic retrieval and matched-output development ablation (v0.8.2)."""
import argparse
from dataclasses import asdict
import hashlib
import json
import math
from pathlib import Path
import time
from urllib.request import Request, build_opener, ProxyHandler
from .checker import ValidationError, load_corpus, load_jsonl, closure, decide
from .retrieval import document_text
from .graph import GraphIndex, load_graph, WEIGHTS, SEEDS, ALPHA
from .scope_search import detect_goal
from .condition_search import applicability_diagnostics, STATUS_ORDER
from .llm_search import NoRedirect, strict_json

MODEL = 'qwen3-embedding:0.6b'
ROOT = 'http://127.0.0.1:11434'
INSTRUCTION = 'Given a mathematical question, retrieve relevant mathematical results or algorithms.'
MAX_RESPONSE = 16 * 1024 * 1024


def query_text(text):
    if not isinstance(text,str) or not text.strip():
        raise ValidationError('nonempty query text required')
    return f'Instruct: {INSTRUCTION}\nQuery: {text}'


def request_json(path, payload=None, timeout=120):
    if not 0 < timeout <= 600: raise ValidationError('timeout must be in (0,600]')
    req=Request(ROOT+path,data=None if payload is None else json.dumps(payload).encode(),
                headers={'Content-Type':'application/json'})
    with build_opener(ProxyHandler({}),NoRedirect()).open(req,timeout=timeout) as response:
        raw=response.read(MAX_RESPONSE+1)
    if len(raw)>MAX_RESPONSE: raise ValidationError('response too large')
    obj=strict_json(raw)
    if not isinstance(obj,dict): raise ValidationError('expected response object')
    return obj


def normalize(vector):
    if not isinstance(vector,list) or not vector or any(type(x) not in (int,float) or not math.isfinite(x) for x in vector):
        raise ValidationError('embedding must be a finite numeric vector')
    norm=math.hypot(*vector)
    if not math.isfinite(norm) or norm==0: raise ValidationError('invalid embedding norm')
    return tuple(x/norm for x in vector)


def validate_vectors(vectors,count,dimension=None):
    if not isinstance(vectors,list) or len(vectors)!=count or not count:
        raise ValidationError('embedding count mismatch')
    result=[normalize(v) for v in vectors]
    dim=dimension if dimension is not None else len(result[0])
    if any(len(v)!=dim for v in result): raise ValidationError('embedding dimension mismatch')
    return result


class OllamaEmbedder:
    def __init__(self,timeout=120,transport=request_json):
        self.timeout=timeout; self.transport=transport; self.calls=[]
        tags=transport('/api/tags',None,timeout)
        entries=[m for m in tags.get('models',[]) if m.get('name')==MODEL or m.get('model')==MODEL]
        if len(entries)!=1 or not isinstance(entries[0].get('digest'),str) or not entries[0]['digest']:
            raise ValidationError('exact installed local embedding model not found')
        self.digest=entries[0]['digest']
        self.version=transport('/api/version',None,timeout).get('version')
    def embed(self,texts):
        if not isinstance(texts,list) or not texts or any(not isinstance(t,str) or not t.strip() for t in texts):
            raise ValidationError('nonempty text batch required')
        start=time.monotonic()
        body=self.transport('/api/embed',{'model':MODEL,'input':texts,'truncate':False},self.timeout)
        if body.get('model')!=MODEL: raise ValidationError('unexpected reported model')
        vectors=body.get('embeddings'); validate_vectors(vectors,len(texts))
        self.calls.append({'count':len(texts),'wall_seconds':time.monotonic()-start,
                           'reported_model':body['model'],'total_duration_ns':body.get('total_duration'),
                           'load_duration_ns':body.get('load_duration'),'prompt_eval_count':body.get('prompt_eval_count')})
        return vectors


class SemanticIndex:
    def __init__(self,records,graph,embedder):
        self.records={r['statement_id']:r for r in records}
        if len(self.records)!=len(records) or not records or self.records.keys()!=graph.records.keys():
            raise ValidationError('invalid corpus or graph mismatch')
        self.graph=graph; self.embedder=embedder; self.ids=sorted(self.records)
        self.texts=[document_text(self.records[sid]) for sid in self.ids]
        self.vectors=validate_vectors(embedder.embed(self.texts),len(self.ids))
        self.dimension=len(self.vectors[0]); self.lexical=GraphIndex(records,graph)
    def query_vectors(self,texts):
        return validate_vectors(self.embedder.embed([query_text(t) for t in texts]),len(texts),self.dimension)
    def semantic(self,vector,graph=False):
        if len(vector)!=self.dimension: raise ValidationError('query dimension mismatch')
        hits=[]
        for sid,v in zip(self.ids,self.vectors):
            cosine=max(-1.,min(1.,math.fsum(a*b for a,b in zip(v,vector))))
            hits.append({'statement_id':sid,'title':self.records[sid]['title'],'cosine':cosine,
                         'score':(cosine+1)/2,'graph_support':0.,'expansion_trace':None})
        hits.sort(key=lambda h:(-h['score'],h['statement_id']))
        if graph:
            boosts={}
            for seed in hits[:SEEDS]:
                for e in self.graph.neighbors(seed['statement_id']):
                    val=seed['score']*WEIGHTS[e['relation']]; tie=(seed['statement_id'],e['edge_id'])
                    old=boosts.get(e['statement_id'])
                    if old is None or val>old[0] or (val==old[0] and tie<old[1]):
                        boosts[e['statement_id']]=(val,tie,dict(e,seed_id=seed['statement_id']))
            for h in hits:
                if h['statement_id'] in boosts:
                    val,_,trace=boosts[h['statement_id']]; h['graph_support']=val; h['expansion_trace']=trace; h['score']+=ALPHA*val
            hits.sort(key=lambda h:(-h['score'],h['statement_id']))
        return hits
    def rank(self,text,vector,method,graph,budget):
        if type(budget) is not int or budget<=0: raise ValidationError('positive candidate budget required')
        if method=='semantic': return self.semantic(vector,graph)[:budget]
        engine=self.lexical if graph else self.lexical.lexical
        return engine.search(text,method,budget)


def apply_scope(records,hits,text,facts,k,conditioned):
    resolved,_=closure(facts); goal=detect_goal(text)
    annotated=[dict(h,base_rank=i,condition_check=asdict(decide(records[h['statement_id']],resolved,records[h['statement_id']]['task']))) for i,h in enumerate(hits,1)]
    if conditioned:
        annotated=[h for h in annotated if goal['status']=='identified' and records[h['statement_id']]['task']==goal['task'] and h['condition_check']['status']!='guarantee_not_met']
        annotated.sort(key=lambda h:(STATUS_ORDER[h['condition_check']['status']],h['base_rank']))
    return annotated[:k]


def evaluate(index,queries,facts,gold,k=5,budget=10):
    if type(k) is not int or type(budget) is not int or not 0<k<=budget: raise ValidationError('require 0 < k <= budget')
    ids={q['query_id'] for q in queries}
    if not ids or len(ids)!=len(queries) or ids!=set(facts) or ids!=set(gold): raise ValidationError('query IDs mismatch')
    vectors=index.query_vectors([q['text'] for q in queries]); runs=[]
    for q,v in zip(queries,vectors):
        qid=q['query_id']; text=q['text']
        for method in ('bm25','tfidf','semantic'):
            for graph in (False,True):
                pool=index.rank(text,v,method,graph,budget)
                for conditioned in (False,True):
                    hits=apply_scope(index.records,pool,text,facts[qid],k,conditioned)
                    relevant={sid for sid,r in index.records.items() if r['task']==gold[qid]['task']}
                    statuses={sid:decide(index.records[sid],facts[qid],gold[qid]['task']).status for sid in relevant}
                    name=method+('+graph' if graph else '')+('+scope+conditions' if conditioned else '')
                    d=applicability_diagnostics(hits,relevant,statuses,k)
                    runs.append({'query_id':qid,'method':name,'candidate_count':len(pool),'hits':hits,'diagnostics':d})
    keys=('precision_at_k','recall_at_k','reciprocal_rank_at_k','applicable_precision_at_k','applicable_recall_at_k','relevant_guarantee_not_met_at_k','irrelevant_at_k','unfilled_at_k','returned')
    summary={}
    for name in sorted({r['method'] for r in runs}):
        ds=[r['diagnostics'] for r in runs if r['method']==name]
        summary[name]={key:sum(vals)/len(vals) if (vals:=[d[key] for d in ds if d[key] is not None]) else None for key in keys}
    return {'scope':'Development proxy, oracle structured facts; no independent labels or matched computation cost claim.', 'k':k,'candidate_budget':budget,'query_count':len(queries),'run_count':len(runs),'summary':summary,'runs':runs}


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--data',type=Path,default=Path('archive/data'))
    mode=p.add_mutually_exclusive_group(required=True); mode.add_argument('--query'); mode.add_argument('--text'); mode.add_argument('--evaluate',action='store_true')
    p.add_argument('--k',type=int,default=5); p.add_argument('--budget',type=int,default=10); p.add_argument('--timeout',type=int,default=300); p.add_argument('--out',type=Path)
    a=p.parse_args()
    try:
        if not 0<a.k<=a.budget: raise ValidationError('require 0 < k <= budget')
        records=load_corpus(a.data); embed=OllamaEmbedder(a.timeout); index=SemanticIndex(records,load_graph(a.data,records),embed)
        qs=load_jsonl(a.data/'retrieval_queries.jsonl','query_id')
        if a.evaluate:
            result=evaluate(index,qs,{q['query_id']:q['facts'] for q in load_jsonl(a.data/'query_facts.jsonl','query_id')},{q['query_id']:q for q in load_jsonl(a.data/'queries.jsonl','query_id')},a.k,a.budget)
        else:
            text=a.text if a.text is not None else next((q['text'] for q in qs if q['query_id']==a.query),None)
            v=index.query_vectors([text])[0]
            result={'text':text,'hits':{m+('+graph' if g else ''):index.rank(text,v,m,g,a.budget)[:a.k] for m in ('bm25','tfidf','semantic') for g in (False,True)}}
        result['embedding']={'execution':'live_loopback','model':MODEL,'digest':embed.digest,'server_version':embed.version,'dimension':index.dimension,'query_instruction':INSTRUCTION,'calls':embed.calls,'corpus_sha256':hashlib.sha256((a.data/'statements.jsonl').read_bytes()).hexdigest(),'query_file_sha256':hashlib.sha256((a.data/'retrieval_queries.jsonl').read_bytes()).hexdigest()}
        output=json.dumps(result,indent=2,ensure_ascii=True,allow_nan=False)+'\n'
        if a.out: a.out.write_text(output,encoding='utf-8')
        else: print(output,end='')
    except (OSError,ValueError,TypeError,KeyError,AttributeError) as exc: p.exit(2,f'error: {exc}\n')

if __name__=='__main__': main()
