"""Typed graph inspection and development retrieval comparison CLI."""
import argparse,json
from pathlib import Path
from .checker import ValidationError,load_corpus,load_jsonl
from .graph import load_graph,GraphIndex,SEEDS,ALPHA,WEIGHTS
from .search import diagnostics
from .retrieval import METHODS


def evaluate(index,records,queries,gold,k):
    if not queries or set(gold)!={q['query_id'] for q in queries}: raise ValidationError('query IDs do not match')
    runs=[]
    for q in queries:
        for method in METHODS:
            # Only the text is passed into retrieval. Gold task used after ranking.
            base=index.lexical.search(q['text'],method,k)
            graph=index.search(q['text'],method,k)
            relevant={s['statement_id'] for s in records if s['task']==gold[q['query_id']]['task']}
            for name,hits in ((method,base),(method+'+graph',graph)):
                runs.append({'query_id':q['query_id'],'method':name,'hits':hits,'diagnostics':diagnostics(hits,relevant,k)})
    summary={}
    for m in sorted({r['method'] for r in runs}):
        ds=[r['diagnostics'] for r in runs if r['method']==m]
        summary[m]={key:sum(d[key] for d in ds if d[key] is not None)/sum(d[key] is not None for d in ds) for key in ('precision_at_k','recall_at_k','reciprocal_rank_at_k','returned')}
        summary[m]['zero_hit_queries']=sum(d['returned']==0 for d in ds)
    return {'scope':'development task-match proxy; local draft graph, not independent relevance or applicability', 'k':k,'query_count':len(queries),'graph':index.graph.stats(),'parameters':{'seed_count':SEEDS,'alpha':ALPHA,'weights':WEIGHTS,'hops':1},'summary':summary,'runs':runs}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data',type=Path,default=Path('archive/data'))
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--text'); mode.add_argument('--query'); mode.add_argument('--neighbors'); mode.add_argument('--stats',action='store_true'); mode.add_argument('--evaluate',action='store_true')
    p.add_argument('--method',choices=METHODS,default='bm25'); p.add_argument('--k',type=int,default=5); p.add_argument('--out',type=Path)
    a=p.parse_args()
    try:
        if a.k<=0: raise ValidationError('k must be positive')
        records=load_corpus(a.data); graph=load_graph(a.data,records); index=GraphIndex(records,graph)
        if a.stats: result=graph.stats()
        elif a.neighbors is not None: result={'node':a.neighbors,'neighbors':graph.neighbors(a.neighbors)}
        elif a.text is not None: result={'text':a.text,'method':a.method+'+graph','hits':index.search(a.text,a.method,a.k)}
        else:
            qs=load_jsonl(a.data/'retrieval_queries.jsonl','query_id')
            if a.evaluate: result=evaluate(index,records,qs,{q['query_id']:q for q in load_jsonl(a.data/'queries.jsonl','query_id')},a.k)
            else:
                q=next((q for q in qs if q['query_id']==a.query),None)
                if q is None: raise ValidationError('query ID not found')
                result={'query_id':a.query,'text':q['text'],'method':a.method+'+graph','hits':index.search(q['text'],a.method,a.k)}
        output=json.dumps(result,indent=2,ensure_ascii=True,sort_keys=True)+'\n'
        if a.out: a.out.write_text(output,encoding='utf-8')
        else: print(output,end='')
    except (ValidationError,OSError,KeyError,TypeError) as e: p.exit(2,f'error: {e}\n')

if __name__=='__main__': main()
