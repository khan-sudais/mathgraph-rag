"""100-record development-only retrieval. Explicit caller task and facts; no gold labels."""
import argparse
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import time
from .checker import closure, decide, load_jsonl, ValidationError
from .corpus_review import validate_batch5
from .budget_study import GRID, SEED_LIST, adjacency, graph_rank, rewire
from .graph import SEEDS, ALPHA, WEIGHTS
from .retrieval import LexicalIndex
from .semantic_search import OllamaEmbedder, SemanticIndex, MODEL, INSTRUCTION

DEV = Path('archive/expanded_development/queries.jsonl')

def hash_file(path):
    return sha256(path.read_bytes()).hexdigest()

def validate_queries(queries, records):
    tasks={r['task'] for r in records}
    ids=set()
    for q in queries:
        if set(q)!={'query_id','pair_id','domain','text','task','facts'}:
            raise ValidationError('unexpected development input fields')
        if not isinstance(q['query_id'],str) or not q['query_id'].startswith('DEVX-') or q['query_id'] in ids:
            raise ValidationError('development query IDs required; benchmark prohibited')
        ids.add(q['query_id'])
        if q['task'] not in tasks or any(not isinstance(q[k],str) or not q[k].strip() for k in ('text','domain','pair_id')):
            raise ValidationError('explicit valid task and text required')
        closure(q['facts'])
    if not ids: raise ValidationError('empty development set')

def select(records, ranking, task, facts, budget, k):
    if type(budget) is not int or type(k) is not int or not 0<k<=budget:
        raise ValidationError('require 0 < k <= budget')
    resolved,_=closure(facts)
    checks=[]
    for i,h in enumerate(ranking[:budget],1):
        sid=h['statement_id']; d=asdict(decide(records[sid],resolved,task))
        checks.append(dict(statement_id=sid,base_rank=i,**{key:v for key,v in d.items() if key!='statement_id'}))
    kept=[c for c in checks if c['status'] in ('supported','unknown')]
    kept.sort(key=lambda c:(c['status']!='supported',c['base_rank']))
    kept=kept[:k]
    return checks,[c['statement_id'] for c in kept],[c['statement_id'] for c in kept if c['status']=='supported']

def run(queries, records, graph, embedder=None):
    validate_queries(queries,records)
    start=time.perf_counter(); lookup={r['statement_id']:r for r in records}
    edges=list(graph.edges.values()); variants={'real':edges,'alternative_only':[e for e in edges if e['relation']=='alternative_for'],'no_contrast':[e for e in edges if e['relation']!='contrasts_scope']}; controls={}
    for seed in SEED_LIST:
        name=f'null_{seed}'; variants[name],controls[name]=rewire(edges,seed)
    adjs={name:adjacency(es) for name,es in variants.items()}
    lex=LexicalIndex(records); sem=SemanticIndex(records,graph,embedder) if embedder is not None else None
    vectors=sem.query_vectors([q['text'] for q in queries]) if sem else [None]*len(queries)
    methods=['bm25','tfidf']+(['semantic'] if sem else [])
    configs={}; full=[]; audits=[]
    for q,v in zip(queries,vectors):
        for method in methods:
            tick=time.perf_counter(); base=sem.semantic(v) if method=='semantic' else lex.search(q['text'],method,len(records)); base_time=time.perf_counter()-tick
            for variant in ['none',*variants]:
                tick=time.perf_counter(); rank=base if variant=='none' else graph_rank(base,lookup,adjs[variant],method); graph_time=time.perf_counter()-tick
                full.append(dict(query_id=q['query_id'],method=method,variant=variant,ranking=rank,base_score_seconds=base_time,graph_rank_seconds=graph_time,seeds=[h['statement_id'] for h in base[:SEEDS]] if variant!='none' else []))
                for budget,k in GRID:
                    checks,returned,supported=select(lookup,rank,q['task'],q['facts'],budget,k)
                    audits.append(dict(query_id=q['query_id'],method=method,variant=variant,budget=budget,k=k,candidate_checks=checks))
                    for mode,ids,recs in [('raw',[h['statement_id'] for h in rank[:k]],None),('checked',returned,supported)]:
                        key=f'{method}/{variant}/{mode}/B{budget}/k{k}'
                        configs.setdefault(key,dict(id=key,method=method,variant=variant,mode=mode,budget=budget,k=k,runs=[]))['runs'].append(dict(query_id=q['query_id'],returned_ids=ids,recommended_ids=recs))
    return dict(status='development_only_unscored',note='Explicit user task and facts, not natural-language extraction or independent evaluation. Recommended IDs are provisional encoded-condition matches only, not verified mathematical conclusions. Candidate budget is not matched compute.',execution='live_loopback' if sem else 'offline_lexical',query_count=len(queries),record_count=len(records),configuration_count=len(configs),run_count=sum(len(c['runs']) for c in configs.values()),parameters=dict(grid=GRID,seed_count=SEEDS,alpha=ALPHA,weights=WEIGHTS,null_seeds=SEED_LIST),control_diagnostics=controls,synthetic_edges={n:variants[n] for n in controls},embedding=dict(model=MODEL,digest=embedder.digest,server_version=embedder.version,dimension=sem.dimension,query_instruction=INSTRUCTION,calls=embedder.calls) if sem else None,configurations=list(configs.values()),full_rankings=full,candidate_audits=audits,wall_seconds=time.perf_counter()-start)

def compact_report(result):
    # Counts describe engine output, not mathematical accuracy.
    keys=('status','note','execution','query_count','record_count','configuration_count','run_count','parameters','control_diagnostics','embedding','input_sha256','wall_seconds')
    report={key:result[key] for key in keys if key in result}
    report['configuration_counts']=[dict(id=c['id'],returned=sum(len(r['returned_ids']) for r in c['runs']),provisional_supported=sum(len(r['recommended_ids']) for r in c['runs']) if c['mode']=='checked' else None,empty=sum(not r['returned_ids'] for r in c['runs'])) for c in result['configurations']]
    report['selected_runs']=[c for c in result['configurations'] if (c['budget'],c['k']) in ((3,3),(5,5),(10,5)) and c['variant'] in ('none','real','alternative_only','no_contrast')]
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--live',action='store_true'); p.add_argument('--timeout',type=int,default=300); p.add_argument('--out',type=Path,required=True); p.add_argument('--summary',type=Path); a=p.parse_args()
    try:
        if a.out.exists() or (a.summary and (a.summary.exists() or a.summary.resolve()==a.out.resolve())): raise ValidationError('refusing overwrite; choose new distinct output paths')
        _,rs,g=validate_batch5(); queries=load_jsonl(DEV,'query_id')
        result=run(queries,rs,g,OllamaEmbedder(a.timeout) if a.live else None)
        result['input_sha256']={str(f):hash_file(f) for f in (DEV,Path('archive/data_expanded_batch5/statements.jsonl'),Path('archive/data_expanded_batch5/edges.jsonl'),Path('archive/data_expanded_batch5/manifest.json'))}
        with a.out.open('x',encoding='utf8') as f: json.dump(result,f,indent=2,allow_nan=False); f.write('\n')
        if a.summary:
            with a.summary.open('x',encoding='utf8') as f: json.dump(compact_report(result),f,indent=2,allow_nan=False); f.write('\n')
        print(f"{result['execution']}: {result['run_count']} unscored runs, {result['configuration_count']} configurations -> {a.out}")
    except (OSError,ValueError,TypeError,KeyError) as exc: p.exit(2,f'error: {exc}\n')
if __name__=='__main__': main()
