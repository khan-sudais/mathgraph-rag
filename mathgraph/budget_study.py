"""Controlled development-only candidate-budget and graph ablations. No gold inputs to ranking."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import random
import time
from .checker import load_corpus, load_jsonl, decide, ValidationError
from .graph import load_graph, WEIGHTS, SYMMETRIC, ALPHA, SEEDS
from .retrieval import LexicalIndex
from .semantic_search import SemanticIndex, OllamaEmbedder, apply_scope, MODEL, INSTRUCTION
from .condition_search import applicability_diagnostics
from .scope_search import detect_goal

GRID = [(b,k) for b in (3,5,10) for k in (1,3,5) if k<=b]
SEED_LIST = tuple(range(100,110))
MODES = ('raw','scope','checked')
METRICS = ('precision_at_k','recall_at_k','reciprocal_rank_at_k','applicable_precision_at_k','applicable_recall_at_k','applicable_rr_at_k','relevant_guarantee_not_met_at_k','relevant_unknown_at_k','irrelevant_at_k','unfilled_at_k','returned')

def canonical(a,b,t):
    return tuple(sorted((a,b))) if t in SYMMETRIC else (a,b)

def typed_degrees(edges):
    c=Counter()
    for e in edges:
        a,b,t=e['source'],e['target'],e['relation']
        if t in SYMMETRIC:
            c[t,a,'undirected']+=1; c[t,b,'undirected']+=1
        else:
            c[t,a,'out']+=1; c[t,b,'in']+=1
    return c

def rewire(edges, seed, attempts_per_type=500):
    """Type-specific double-edge switches, preserving undirected or in/out degrees.
    Synthetic endpoints are NOT source-backed mathematical annotations."""
    rng=random.Random(seed); groups=defaultdict(list)
    for e in edges:
        t=e['relation']; groups[t].append(canonical(e['source'],e['target'],t))
    out=[]; info={}
    for t, pairs in sorted(groups.items()):
        pairs=sorted(pairs); original=set(pairs); current=set(pairs); accepted=0
        for _ in range(attempts_per_type):
            if len(current)<2: break
            e,f=rng.sample(sorted(current),2); a,b=e; c,d=f
            if t in SYMMETRIC:
                if rng.randrange(2): a,b=b,a
                if rng.randrange(2): c,d=d,c
            if len({a,b,c,d})!=4: continue
            g,h=canonical(a,d,t),canonical(c,b,t)
            if g==h or g in current or h in current: continue
            current.difference_update((e,f)); current.update((g,h)); accepted+=1
        info[t]={'accepted_switches':accepted,'changed_edges':len(current-original),'edge_count':len(original)}
        for i,(a,b) in enumerate(sorted(current),1):
            out.append({'edge_id':f'NULL-{seed}-{t}-{i}', 'source':a,'target':b,'relation':t,'synthetic':True})
    if typed_degrees(edges)!=typed_degrees(out): raise AssertionError('degree invariant violated')
    return out,info

def adjacency(edges):
    adj=defaultdict(list)
    for e in edges:
        a,b,t=e['source'],e['target'],e['relation']
        adj[a].append({'statement_id':b,'edge_id':e['edge_id'],'relation':t,'direction':'forward','synthetic':e.get('synthetic',False)})
        if t in SYMMETRIC: adj[b].append({'statement_id':a,'edge_id':e['edge_id'],'relation':t,'direction':'reverse','synthetic':e.get('synthetic',False)})
    return adj

def graph_rank(base,records,adj,method):
    if not base: return []
    norm=1 if method=='semantic' else base[0]['score']
    scores={h['statement_id']:h['score']/norm for h in base}; support={}; trace={}
    for h in base[:SEEDS]:
        a=h['statement_id']
        for edge in adj.get(a,[]):
            b=edge['statement_id']; val=scores[a]*WEIGHTS[edge['relation']]
            tie=(a,edge['edge_id'])
            if b not in support or val>support[b] or (val==support[b] and tie<trace[b][0]):
                support[b]=val; trace[b]=(tie,dict(edge,seed_id=a))
    hits=[{'statement_id':s,'title':records[s]['title'],'score':scores.get(s,0)+ALPHA*support.get(s,0),'base_score':scores.get(s,0),'graph_support':support.get(s,0),'expansion_trace':trace[s][1] if s in trace else None} for s in scores.keys()|support.keys()]
    return sorted(hits,key=lambda h:(-h['score'],h['statement_id']))

def filter_pool(records,rank,text,facts,budget,k,mode):
    pool=rank[:budget]
    if mode=='checked': return apply_scope(records,pool,text,facts,k,True)
    hits=apply_scope(records,pool,text,facts,len(pool),False)
    if mode=='scope':
        goal=detect_goal(text)
        hits=[h for h in hits if goal['status']=='identified' and records[h['statement_id']]['task']==goal['task']]
    return hits[:k]

def summarize(rows):
    groups=defaultdict(list)
    for r in rows: groups[r['method'],r['variant'],r['mode'],r['budget'],r['k']].append(r['diagnostics'])
    result=[]
    for (method,variant,mode,budget,k),ds in sorted(groups.items()):
        d={m:sum(v)/len(v) if (v:=[x[m] for x in ds if x[m] is not None]) else None for m in METRICS}
        result.append(dict(method=method,variant=variant,mode=mode,budget=budget,k=k,eligible=sum(x['has_supported_gold'] for x in ds),queries=len(ds),**d))
    return result

def run(data,live=False,timeout=300):
    start=time.perf_counter(); manifest=json.loads((data/'manifest.json').read_text())
    hashes={f:sha256((data/f).read_bytes()).hexdigest() for f in manifest['hashes']}
    if hashes!=manifest['hashes']: raise ValidationError('data hash mismatch')
    rs=load_corpus(data); records={r['statement_id']:r for r in rs}; graph=load_graph(data,rs)
    edges=list(graph.edges.values()); variants={'real':edges,'alternative_only':[e for e in edges if e['relation']=='alternative_for'],'no_contrast':[e for e in edges if e['relation']!='contrasts_scope']}; controls={}
    for seed in SEED_LIST:
        variant=f'null_{seed}'; variants[variant],controls[variant]=rewire(edges,seed)
    adjs={v:adjacency(es) for v,es in variants.items()}
    qs=load_jsonl(data/'retrieval_queries.jsonl','query_id'); facts={q['query_id']:q['facts'] for q in load_jsonl(data/'query_facts.jsonl','query_id')}; gold={q['query_id']:q for q in load_jsonl(data/'queries.jsonl','query_id')}
    if {q['query_id'] for q in qs}!=set(facts) or set(facts)!=set(gold): raise ValidationError('query IDs mismatch')
    lex=LexicalIndex(rs); sem=None; vs={}
    if live:
        embed=OllamaEmbedder(timeout); sem=SemanticIndex(rs,graph,embed); vs=dict(zip([q['query_id'] for q in qs],sem.query_vectors([q['text'] for q in qs])))
    methods=['bm25','tfidf']+(['semantic'] if live else []); rows=[]; rankings=[]; upper=[]
    for q in qs:
        qid,text=q['query_id'],q['text']
        relevant={sid for sid,r in records.items() if r['task']==gold[qid]['task']}; statuses={sid:decide(records[sid],facts[qid],gold[qid]['task']).status for sid in relevant}
        # Evaluation labels only consumed by diagnostics, never the ranker or scope filter.
        for method in methods:
            tick=time.perf_counter(); base=sem.semantic(vs[qid]) if method=='semantic' else lex.search(text,method,len(rs)); base_time=time.perf_counter()-tick
            for variant in ['none',*variants]:
                tick=time.perf_counter(); rank=base if variant=='none' else graph_rank(base,records,adjs[variant],method); rank_time=time.perf_counter()-tick
                rankings.append({'query_id':qid,'method':method,'variant':variant,'base_score_seconds':base_time,'graph_rank_seconds':rank_time,'seeds':[h['statement_id'] for h in base[:SEEDS]] if variant!='none' else [],'ranking':rank})
                for b,k in GRID:
                    for mode in MODES:
                        hits=filter_pool(records,rank,text,facts[qid],b,k,mode)
                        rows.append({'query_id':qid,'method':method,'variant':variant,'mode':mode,'budget':b,'k':k,'candidate_count':min(b,len(rank)),'hits':[{'id':h['statement_id'],'status':h['condition_check']['status'],'base_rank':h['base_rank']} for h in hits],'diagnostics':applicability_diagnostics(hits,relevant,statuses,k)})
            if method==methods[0]:
                # Full corpus scope lookup, lexicographic order only, explicitly not matched budget.
                full=[{'statement_id':sid} for sid in sorted(records)]
                for k in (1,3,5):
                    hits=filter_pool(records,full,text,facts[qid],len(records),k,'checked')
                    upper.append({'query_id':qid,'k':k,'hits':[h['statement_id'] for h in hits],'diagnostics':applicability_diagnostics(hits,relevant,statuses,k)})
    return {'scope':'Exploratory development only; supplied facts and same-checker proxy labels. Budget caps inputs to filtering, not scoring cost. Synthetic controls are not mathematical evidence.','execution':'live_loopback' if live else 'offline_lexical','hashes':hashes,'parameters':{'grid':GRID,'seed_count':SEEDS,'alpha':ALPHA,'weights':WEIGHTS,'null_seeds':SEED_LIST,'null_attempts_per_type':500},'control_diagnostics':controls,'synthetic_edges':{v:variants[v] for v in controls},'embedding':{'model':MODEL,'digest':embed.digest,'server_version':embed.version,'dimension':sem.dimension,'query_instruction':INSTRUCTION,'calls':embed.calls} if live else None,'run_count':len(rows),'summary':summarize(rows),'rankings':rankings,'runs':rows,'full_corpus_diagnostic':upper,'wall_seconds':time.perf_counter()-start}

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--data',type=Path,default=Path('archive/data')); p.add_argument('--live',action='store_true'); p.add_argument('--timeout',type=int,default=300); p.add_argument('--out',type=Path,required=True); a=p.parse_args()
    try:
        result=run(a.data,a.live,a.timeout); a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n',encoding='utf-8'); print(f"{result['execution']}: {result['run_count']} runs -> {a.out}")
    except (OSError,ValueError,TypeError,KeyError,AttributeError) as exc: p.exit(2,f'error: {exc}\n')
if __name__=='__main__': main()
