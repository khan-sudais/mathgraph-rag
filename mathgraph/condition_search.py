"""Condition-aware retrieval and development-only ablation.
Supplied facts are inputs, not automatically inferred from natural language.
Candidate condition checks do not establish relevance to the requested task.
"""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
from .checker import ValidationError, closure, decide, load_corpus, load_jsonl
from .graph import GraphIndex, load_graph, SEEDS, ALPHA, WEIGHTS
from .retrieval import METHODS
from .search import diagnostics

STATUS_ORDER = {'supported': 0, 'unknown': 1, 'guarantee_not_met': 2}
CONFIGS = tuple((method, graph, conditioned) for method in METHODS
                for graph in (False, True) for conditioned in (False, True))


def name_for(method, graph, conditioned):
    return method + ('+graph' if graph else '') + ('+conditions' if conditioned else '')


class ConditionIndex:
    def __init__(self, records, graph):
        self.index = GraphIndex(records, graph)
        self.records = self.index.lexical.records

    def search(self, text, facts, method='bm25', k=5, *, graph=False, conditioned=True):
        if type(k) is not int or k <= 0:
            raise ValidationError('k must be a positive integer')
        resolved, trace = closure(facts)
        engine = self.index if graph else self.index.lexical
        # Annotate the full existing candidate pool; do not introduce unseen candidates.
        hits = engine.search(text, method, len(self.records))
        annotated = []
        for rank, hit in enumerate(hits, 1):
            record = self.records[hit['statement_id']]
            # Use candidate scope only, never a hidden query task. No claim of relevance.
            decision = asdict(decide(record, resolved, record['task']))
            annotated.append(dict(hit, base_rank=rank, condition_check=decision,
                                  candidate_task=record['task']))
        if conditioned:
            annotated.sort(key=lambda h: (STATUS_ORDER[h['condition_check']['status']], h['base_rank']))
        return {'method': name_for(method, graph, conditioned), 'text':text,
                'resolved_facts': resolved, 'derivations': trace,
                'candidate_count': len(annotated), 'hits': annotated[:k],
                'note':'Condition status checks candidate guarantees only; relevance is not established.'}


def applicability_diagnostics(hits, relevant, statuses, k):
    supported = {sid for sid in relevant if statuses[sid] == 'supported'}
    ids = [h['statement_id'] for h in hits]
    rel = [sid for sid in ids if sid in relevant]
    n_supported = sum(sid in supported for sid in ids)
    n_rejected = sum(statuses[sid] == 'guarantee_not_met' for sid in rel)
    n_unknown = sum(statuses[sid] == 'unknown' for sid in rel)
    return dict(diagnostics(hits, relevant, k),
                applicable_precision_at_k=n_supported/k,
                applicable_recall_at_k=n_supported/len(supported) if supported else None,
                applicable_rr_at_k=next((1/i for i,sid in enumerate(ids,1) if sid in supported),0.0) if supported else None,
                relevant_guarantee_not_met_at_k=n_rejected/k,
                relevant_unknown_at_k=n_unknown/k,
                irrelevant_at_k=(len(ids)-len(rel))/k,
                unfilled_at_k=(k-len(ids))/k,
                all_candidate_guarantee_not_met_at_k=sum(h['condition_check']['status']=='guarantee_not_met' for h in hits)/k,
                supported_hit=bool(n_supported), has_supported_gold=bool(supported),
                top1_supported_but_other_task=bool(hits and hits[0]['condition_check']['status']=='supported' and ids[0] not in relevant))


def evaluate(index, queries, facts_by_id, gold, k):
    ids={q['query_id'] for q in queries}
    if not queries or len(ids)!=len(queries) or ids!=set(facts_by_id) or ids!=set(gold):
        raise ValidationError('query IDs do not match')
    if type(k) is not int or k<=0: raise ValidationError('k must be positive')
    runs=[]
    for q in queries:
        qid=q['query_id']; facts=facts_by_id[qid]
        # Labels only used after rankings have been generated.
        outputs=[index.search(q['text'], facts, m,k,graph=g,conditioned=c) for m,g,c in CONFIGS]
        relevant={sid for sid,s in index.records.items() if s['task']==gold[qid]['task']}
        statuses={sid:decide(index.records[sid],facts,gold[qid]['task']).status for sid in relevant}
        for output in outputs:
            runs.append(dict(output,query_id=qid,diagnostics=applicability_diagnostics(output['hits'],relevant,statuses,k)))
    summary={}
    keys=('precision_at_k','recall_at_k','reciprocal_rank_at_k','applicable_precision_at_k',
          'applicable_recall_at_k','applicable_rr_at_k','relevant_guarantee_not_met_at_k',
          'relevant_unknown_at_k','irrelevant_at_k','unfilled_at_k','all_candidate_guarantee_not_met_at_k','returned')
    for m,g,c in CONFIGS:
        name=name_for(m,g,c); ds=[r['diagnostics'] for r in runs if r['method']==name]
        s={}
        for key in keys:
            vals=[d[key] for d in ds if d[key] is not None]; s[key]=sum(vals)/len(vals) if vals else None
        s['queries_with_supported_gold']=sum(d['has_supported_gold'] for d in ds)
        s['queries_with_supported_hit']=sum(d['supported_hit'] for d in ds)
        s['top1_supported_but_other_task_queries']=sum(d['top1_supported_but_other_task'] for d in ds)
        summary[name]=s
    return {'scope':'Development proxy only: task labels and the same checker generate evaluation judgments; not independent applicability validation. Structured facts supplied, not extracted.',
            'k':k,'query_count':len(queries),'run_count':len(runs),'graph':index.index.graph.stats(),
            'parameters':{'condition_priority':list(STATUS_ORDER),'seed_count':SEEDS,'alpha':ALPHA,'weights':WEIGHTS,'hops':1},
            'summary':summary,'runs':runs}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data',type=Path,default=Path('archive/data'))
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--text'); mode.add_argument('--query'); mode.add_argument('--evaluate',action='store_true')
    p.add_argument('--facts-file',type=Path,help='JSON object of facts for --text only')
    p.add_argument('--method',choices=METHODS,default='bm25'); p.add_argument('--graph',action='store_true')
    p.add_argument('--baseline',action='store_true',help='Annotate without condition reranking')
    p.add_argument('--k',type=int,default=5); p.add_argument('--out',type=Path)
    a=p.parse_args()
    try:
        if a.k<=0: raise ValidationError('k must be positive')
        if a.facts_file and a.text is None: raise ValidationError('--facts-file requires --text')
        records=load_corpus(a.data); index=ConditionIndex(records,load_graph(a.data,records))
        if a.text is not None:
            facts=json.loads(a.facts_file.read_text(encoding='utf-8')) if a.facts_file else {}
            result=index.search(a.text,facts,a.method,a.k,graph=a.graph,conditioned=not a.baseline)
        else:
            qs=load_jsonl(a.data/'retrieval_queries.jsonl','query_id')
            facts_by_id={q['query_id']:q['facts'] for q in load_jsonl(a.data/'query_facts.jsonl','query_id')}
            if a.evaluate:
                result=evaluate(index,qs,facts_by_id,{q['query_id']:q for q in load_jsonl(a.data/'queries.jsonl','query_id')},a.k)
            else:
                q=next((q for q in qs if q['query_id']==a.query),None)
                if q is None or a.query not in facts_by_id: raise ValidationError('query ID not found')
                result=dict(index.search(q['text'],facts_by_id[a.query],a.method,a.k,graph=a.graph,conditioned=not a.baseline),query_id=a.query)
        output=json.dumps(result,indent=2,ensure_ascii=True,sort_keys=True)+'\n'
        if a.out: a.out.write_text(output,encoding='utf-8')
        else: print(output,end='')
    except (ValidationError,OSError,KeyError,TypeError,ValueError) as e: p.exit(2,f'error: {e}\n')

if __name__=='__main__': main()
