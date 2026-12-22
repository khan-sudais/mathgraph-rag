"""Score frozen rankings against separately supplied exhaustive judgments.
No retrieval, inference, label generation or certification of reviewer independence.
"""
import argparse
import csv
import hashlib
import itertools
import json
import statistics
from pathlib import Path


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(rows, key, kind):
    result = {}
    for row in rows:
        value = row[key]
        require(isinstance(value, str) and bool(value.strip()) and value not in result, f'invalid/duplicate {kind} ID')
        result[value] = row
    require(bool(result), f'empty {kind}')
    return result


def average(values):
    values = [v for v in values if v is not None]
    return statistics.mean(values) if values else None


def score_run(returned, recommended, k, labels):
    direct = {s for s, (r, a) in labels.items() if r == 'direct'}
    applicable = {s for s in direct if labels[s][1] == 'applicable'}
    supporting = {s for s, (r, a) in labels.items() if r == 'supporting'}
    hits = set(returned)
    def rr(target):
        return next((1/i for i, s in enumerate(returned, 1) if s in target), 0.0)
    return {
        'direct_precision_at_k':len(hits & direct)/k,
        'direct_recall_at_k':len(hits & direct)/len(direct) if direct else None,
        'direct_rr_at_k':rr(direct) if direct else None,
        'applicable_precision_at_k':len(hits & applicable)/k,
        'applicable_recall_at_k':len(hits & applicable)/len(applicable) if applicable else None,
        'applicable_rr_at_k':rr(applicable) if applicable else None,
        'applicable_precision_returned':len(hits & applicable)/len(hits) if hits else None,
        'supporting_at_k':len(hits & supporting)/k,
        'conditional_direct_at_k':sum(labels[s]==('direct','conditional') for s in returned)/k,
        'contradicted_direct_at_k':sum(labels[s]==('direct','contradicted') for s in returned)/k,
        'irrelevant_at_k':sum(labels[s][0]=='irrelevant' for s in returned)/k,
        'unfilled_at_k':(k-len(hits))/k,
        'returned_count':len(hits),
        'direct_reference_count':len(direct),
        'applicable_reference_count':len(applicable),
        'recommendation_count':len(recommended) if recommended is not None else None,
        'unsupported_recommendation_count':len(set(recommended)-applicable) if recommended is not None else None,
        'no_applicable_abstention':int(not recommended) if recommended is not None and not applicable else None,
        'eligible_recommended_hit':int(bool(set(recommended)&applicable)) if recommended is not None and applicable else None,
    }


def summarize(rows):
    metrics = rows[0]['metrics']
    return {'queries':len(rows), 'means':{m:average([r['metrics'][m] for r in rows]) for m in metrics},
            'denominators':{m:sum(r['metrics'][m] is not None for r in rows) for m in metrics}}


def evaluate(queries, records, judgments, configurations):
    qmap=unique(queries,'query_id','query')
    smap=unique(records,'statement_id','record')
    require(all(isinstance(q.get('domain'),str) and q['domain'].strip() and isinstance(q.get('pair_id'),str) and q['pair_id'].strip() for q in queries),'query domain/pair required')
    labels={q:{} for q in qmap}
    for row in judgments:
        q,s=row['query_id'],row['statement_id']
        require(q in qmap and s in smap and s not in labels[q],'unknown/duplicate judgment key')
        r,a=row['relevance'],row['applicability']
        require(r in {'direct','supporting','irrelevant'} and a in {'applicable','conditional','contradicted','not_applicable'},'unresolved or invalid judgment')
        require((r=='irrelevant')==(a=='not_applicable'),'irrelevant must be not_applicable; relevant must have an applicability judgment')
        require(all(isinstance(row.get(f),str) and row[f].strip() for f in ('reviewer','evidence_locator','rationale')),'judgment provenance incomplete')
        labels[q][s]=(r,a)
    require(all(set(v)==set(smap) for v in labels.values()),'exhaustive judgments required; missing labels are not negative labels')
    cmap=unique(configurations,'id','configuration')
    reports={}
    for cid,c in cmap.items():
        k=c['k']; budget=c['budget']; mode=c['mode']
        require(type(k) is int and type(budget) is int and 0<k<=budget,'invalid k/budget')
        require(mode in {'raw','checked'},'invalid mode')
        runs=unique(c['runs'],'query_id','ranking')
        require(set(runs)==set(qmap),'ranking query coverage mismatch')
        rows=[]
        for q in sorted(qmap):
            run=runs[q]; returned=run['returned_ids']; recommended=run['recommended_ids']
            require(isinstance(returned,list) and all(isinstance(s,str) and s in smap for s in returned) and len(set(returned))==len(returned)<=k,'invalid returned IDs')
            if mode=='raw': require(recommended is None,'raw rankings must not claim recommendations')
            else: require(isinstance(recommended,list) and all(isinstance(s,str) and s in returned for s in recommended) and len(set(recommended))==len(recommended),'invalid recommended IDs')
            rows.append({'query_id':q,'pair_id':qmap[q]['pair_id'],'domain':qmap[q]['domain'],'metrics':score_run(returned,recommended,k,labels[q])})
        reports[cid]={'k':k,'budget':budget,'mode':mode,'aggregate':summarize(rows),'domains':{d:summarize([r for r in rows if r['domain']==d]) for d in sorted({r['domain'] for r in rows})},'per_query':rows}
    comparisons=[]
    for left,right in itertools.combinations(sorted(reports),2):
        a,b=reports[left],reports[right]
        if (a['k'],a['budget'],a['mode'])!=(b['k'],b['budget'],b['mode']): continue
        bypair={}; changes=[]
        for x,y in zip(a['per_query'],b['per_query']):
            assert x['query_id']==y['query_id']
            v,w=(r['metrics']['applicable_recall_at_k'] for r in (x,y))
            if v is None: continue
            delta=w-v; changes.append(delta); bypair.setdefault(x['pair_id'],[]).append(delta)
        comparisons.append({'left':left,'right':right,'direction':'right minus left','eligible_queries':len(changes),'mean_query_delta':average(changes),'improved':sum(v>1e-12 for v in changes),'tied':sum(abs(v)<=1e-12 for v in changes),'worse':sum(v< -1e-12 for v in changes),'pair_mean_deltas':{p:average(v) for p,v in sorted(bypair.items())}})
    return {'status':'scored_supplied_labels_not_independently_certified','query_count':len(qmap),'record_count':len(smap),'judgment_count':len(judgments),'configurations':reports,'matched_comparisons':comparisons,'note':'Descriptive metrics only. No inference of reviewer independence, ranking provenance, matched compute, or statistical significance.'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('queries','records','judgments','rankings','out'): p.add_argument('--'+key,type=Path,required=True)
    a=p.parse_args()
    inputs={key:getattr(a,key) for key in ('queries','records','judgments','rankings')}
    require(a.out.resolve() not in {p.resolve() for p in inputs.values()},'output cannot overwrite input')
    def jsonl(path): return [json.loads(l) for l in path.read_text(encoding='utf8').splitlines() if l.strip()]
    with a.judgments.open(encoding='utf-8-sig',newline='') as f: judgments=list(csv.DictReader(f))
    rankings=json.loads(a.rankings.read_text(encoding='utf8'))
    result=evaluate(jsonl(a.queries),jsonl(a.records),judgments,rankings['configurations'])
    result['input_sha256']={key:hashlib.sha256(path.read_bytes()).hexdigest() for key,path in inputs.items()}
    a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n',encoding='utf8')
    print(f"Scored {result['query_count']} queries, {len(result['configurations'])} configurations. Supplied labels only.")

if __name__=='__main__': main()
