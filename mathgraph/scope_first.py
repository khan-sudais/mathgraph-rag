"""Development-only scope-first ablation; same supplied task/facts, no reference labels."""
import argparse
import json
from pathlib import Path
import time
from .checker import load_jsonl, ValidationError
from .corpus_review import validate_batch5
from .expanded_run import DEV, validate_queries, select, hash_file
from .budget_study import GRID, graph_rank, adjacency
from .retrieval import LexicalIndex
from .semantic_search import SemanticIndex, OllamaEmbedder, MODEL


def scoped_base(base, records, task, method):
    """Restrict to caller's task before budgeting, include zero lexical matches."""
    denom = base[0]['score'] if base and method != 'semantic' else 1
    denom = denom or 1
    scores = {h['statement_id']:h['score']/denom for h in base}
    return sorted([dict(statement_id=s, score=scores.get(s,0.0)) for s,r in records.items() if r['task']==task],key=lambda h:(-h['score'],h['statement_id']))


def study(queries, records, graph, embedder=None):
    validate_queries(queries,records)
    start=time.perf_counter(); lookup={r['statement_id']:r for r in records}
    edges=list(graph.edges.values()); lex=LexicalIndex(records)
    sem=SemanticIndex(records,graph,embedder) if embedder is not None else None
    vs=sem.query_vectors([q['text'] for q in queries]) if sem else [None]*len(queries)
    configs={}; diagnostic=[]
    for q,vector in zip(queries,vs):
        scope={s for s,r in lookup.items() if r['task']==q['task']}
        scoped_edges=[e for e in edges if e['source'] in scope and e['target'] in scope]
        direct=[{'statement_id':s} for s in sorted(scope)]
        checks,returned,recs=select(lookup,direct,q['task'],q['facts'],len(scope),len(scope))
        diagnostic.append(dict(query_id=q['query_id'],scope_size=len(scope),checks=checks,returned_ids=returned,provisional_supported_ids=recs))
        for method in ['bm25','tfidf']+(['semantic'] if sem else []):
            base=sem.semantic(vector) if method=='semantic' else lex.search(q['text'],method,len(records))
            scoped=scoped_base(base,lookup,q['task'],method)
            ranks={'global_none':base,'global_real':graph_rank(base,lookup,adjacency(edges),method),
                   'global_alternative':graph_rank(base,lookup,adjacency([e for e in edges if e['relation']=='alternative_for']),method),
                   'scoped_none':scoped,
                   'scoped_real':graph_rank(scoped,lookup,adjacency(scoped_edges),'semantic'),
                   'scoped_alternative':graph_rank(scoped,lookup,adjacency([e for e in scoped_edges if e['relation']=='alternative_for']),'semantic'),
                   'task_lookup':direct}
            for name,rank in ranks.items():
                for b,k in GRID:
                    checks,ids,recs=select(lookup,rank,q['task'],q['facts'],b,k)
                    key=f'{method}/{name}/B{b}/k{k}'
                    configs.setdefault(key,dict(id=key,method=method,variant=name,budget=b,k=k,runs=[]))['runs'].append(dict(query_id=q['query_id'],candidate_ids=[c['statement_id'] for c in checks],returned_ids=ids,recommended_ids=recs))
    counts=[dict(id=c['id'],provisional_supported=sum(len(r['recommended_ids']) for r in c['runs']),queries_with_supported=sum(bool(r['recommended_ids']) for r in c['runs']),returned=sum(len(r['returned_ids']) for r in c['runs'])) for c in configs.values()]
    return dict(status='development_only_unscored',note='Same supplied task and facts across methods; task lookup is a deterministic ID-ordered baseline. Scope-first uses globally computed text scores, not matched scoring compute. Full-scope diagnostic uses same checker, not gold. No benchmark queries.',execution='live_loopback' if sem else 'offline_lexical',query_count=len(queries),record_count=len(records),configuration_count=len(configs),run_count=sum(len(c['runs']) for c in configs.values()),embedding=dict(model=MODEL,digest=embedder.digest,dimension=sem.dimension,calls=embedder.calls) if sem else None,configuration_counts=counts,configurations=list(configs.values()),full_scope_diagnostic=diagnostic,wall_seconds=time.perf_counter()-start)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--live',action='store_true');p.add_argument('--timeout',type=int,default=300);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    try:
        if a.out.exists(): raise ValidationError('refusing overwrite')
        _,rs,g=validate_batch5();qs=load_jsonl(DEV,'query_id')
        result=study(qs,rs,g,OllamaEmbedder(a.timeout) if a.live else None)
        result['input_sha256']={str(f):hash_file(f) for f in (DEV,Path('archive/data_expanded_batch5/statements.jsonl'),Path('archive/data_expanded_batch5/edges.jsonl'),Path('archive/data_expanded_batch5/manifest.json'))}
        with a.out.open('x',encoding='utf8') as f: json.dump(result,f,indent=2,allow_nan=False); f.write('\n')
        print(f"{result['execution']}: {result['run_count']} unscored runs, {result['configuration_count']} configurations -> {a.out}")
    except (OSError,ValueError,TypeError,KeyError) as exc: p.exit(2,f'error: {exc}\n')
if __name__=='__main__': main()
