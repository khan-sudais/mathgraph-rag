"""Exact prefix replay of previously recorded raw top-five rankings, B<=5 only."""
import argparse,json
from hashlib import sha256
from pathlib import Path
from .checker import load_corpus,load_jsonl,decide,ValidationError
from .budget_study import GRID,MODES,filter_pool,summarize
from .condition_search import applicability_diagnostics

def replay(data,source):
    raw=source.read_bytes(); obj=json.loads(raw); provenance=obj['embedding']
    for key,name in [('corpus_sha256','statements.jsonl'),('query_file_sha256','retrieval_queries.jsonl')]:
        if provenance[key]!=sha256((data/name).read_bytes()).hexdigest(): raise ValidationError('replay input hash mismatch')
    if obj['k']!=5 or obj['candidate_budget']!=10: raise ValidationError('expected original k5 B10 result')
    records={r['statement_id']:r for r in load_corpus(data)}; queries={q['query_id']:q['text'] for q in load_jsonl(data/'retrieval_queries.jsonl','query_id')}; facts={q['query_id']:q['facts'] for q in load_jsonl(data/'query_facts.jsonl','query_id')}; gold={q['query_id']:q['task'] for q in load_jsonl(data/'queries.jsonl','query_id')}
    rows=[]; seen=set()
    for r in obj['runs']:
        if r['method'] not in ('semantic','semantic+graph'): continue
        qid=r['query_id']; key=(qid,r['method']); rank=r['hits']
        if key in seen or len(rank)!=5 or len({h['statement_id'] for h in rank})!=5 or [h['base_rank'] for h in rank]!=list(range(1,6)): raise ValidationError('invalid raw prefix')
        seen.add(key); rel={sid for sid,s in records.items() if s['task']==gold[qid]}; statuses={sid:decide(records[sid],facts[qid],gold[qid]).status for sid in rel}
        for b,k in GRID:
            if b>5: continue
            for mode in MODES:
                hits=filter_pool(records,rank,queries[qid],facts[qid],b,k,mode)
                rows.append({'query_id':qid,'method':'semantic','variant':'real' if r['method'].endswith('+graph') else 'none','mode':mode,'budget':b,'k':k,'hits':[{'id':h['statement_id'],'status':h['condition_check']['status'],'base_rank':h['base_rank']} for h in hits],'diagnostics':applicability_diagnostics(hits,rel,statuses,k)})
    if seen!={(q,m) for q in queries for m in ('semantic','semantic+graph')}: raise ValidationError('missing raw prefix')
    return {'execution':'saved_live_prefix_replay','scope':'Exact truncation of previously observed top-five rankings; no new embeddings, no relation ablations or random controls recoverable. Supplied facts and development proxy labels.','source_sha256':sha256(raw).hexdigest(),'embedding':provenance,'run_count':len(rows),'summary':summarize(rows),'runs':rows}

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--data',type=Path,default=Path('archive/data')); p.add_argument('--source',type=Path,default=Path('archive/results/windows-v0.8.2-full.json')); p.add_argument('--out',type=Path,required=True); a=p.parse_args()
    result=replay(a.data,a.source); a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n',encoding='utf-8'); print(f"Replayed {result['run_count']} saved-prefix runs")
if __name__=='__main__':main()
