"""Search CLI and development-only task-match diagnostics."""
import argparse
import json
from pathlib import Path
from .checker import ValidationError, load_corpus, load_jsonl
from .retrieval import LexicalIndex, METHODS


def diagnostics(hits, relevant, k):
    ids = [h['statement_id'] for h in hits]
    found = sum(sid in relevant for sid in ids)
    return {'precision_at_k':found/k, 'recall_at_k':found/len(relevant) if relevant else None,
            'reciprocal_rank_at_k':next((1/i for i,sid in enumerate(ids,1) if sid in relevant),0.0),
            'returned':len(ids), 'task_matches':found}


def evaluate(index, statements, queries, gold, k):
    rows = []
    for q in queries:
        # Retrieval sees the text only; labels are used afterward for diagnostics.
        relevant = {s['statement_id'] for s in statements if s['task']==gold[q['query_id']]['task']}
        for method in METHODS:
            hits=index.search(q['text'],method,k)
            rows.append({'query_id':q['query_id'],'method':method,'hits':hits,
                         'diagnostics':diagnostics(hits,relevant,k)})
    summary={}
    for method in METHODS:
        ds=[r['diagnostics'] for r in rows if r['method']==method]
        summary[method]={key:sum(d[key] for d in ds if d[key] is not None)/sum(d[key] is not None for d in ds)
                         for key in ('precision_at_k','recall_at_k','reciprocal_rank_at_k','returned')}
        summary[method]['zero_hit_queries']=sum(d['returned']==0 for d in ds)
    return {'scope':'development task-match proxy; not independently judged relevance or applicability',
            'k':k,'query_count':len(queries),'summary':summary,'runs':rows}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data',type=Path,default=Path('archive/data'))
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--text')
    mode.add_argument('--query')
    mode.add_argument('--evaluate',action='store_true')
    p.add_argument('--method',choices=METHODS,default='bm25')
    p.add_argument('--k',type=int,default=5)
    p.add_argument('--out',type=Path)
    a=p.parse_args()
    try:
        if a.k<=0: raise ValidationError('k must be positive')
        statements=load_corpus(a.data)
        index=LexicalIndex(statements)
        if a.text is not None:
            result={'method':a.method,'text':a.text,'hits':index.search(a.text,a.method,a.k)}
        else:
            queries=load_jsonl(a.data/'retrieval_queries.jsonl','query_id')
            if a.evaluate:
                gold={q['query_id']:q for q in load_jsonl(a.data/'queries.jsonl','query_id')}
                if not queries or set(gold)!= {q['query_id'] for q in queries}: raise ValidationError('query IDs do not match')
                result=evaluate(index,statements,queries,gold,a.k)
            else:
                q=next((q for q in queries if q['query_id']==a.query),None)
                if q is None: raise ValidationError('query ID not found')
                result={'query_id':a.query,'method':a.method,'text':q['text'],'hits':index.search(q['text'],a.method,a.k)}
        output=json.dumps(result,indent=2,ensure_ascii=True,sort_keys=True)+'\n'
        if a.out: a.out.write_text(output,encoding='utf-8')
        else: print(output,end='')
    except (ValidationError,OSError,KeyError,TypeError) as e:
        p.exit(2,f'error: {e}\n')

if __name__=='__main__': main()
