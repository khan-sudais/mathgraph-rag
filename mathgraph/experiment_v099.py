"""Task-blind development runner. Ranking, provisional applicability and human relevance are separate."""
import argparse
from collections import Counter, defaultdict
from dataclasses import asdict
from hashlib import sha256
import json
import math
from pathlib import Path
import random
import re
import time

from .checker import ValidationError, load_jsonl
from .review_v099 import load_revision
from .retrieval import LexicalIndex, tokenize, document_text
from .semantic_search import OllamaEmbedder, SemanticIndex, MODEL, INSTRUCTION
from .expanded_extract import FACTS, GOALS
from .budget_study import canonical, typed_degrees
from .graph import SYMMETRIC

ROOT = Path(__file__).resolve().parents[1]
DEV = ROOT / 'development_v099' / 'queries.jsonl'
ALPHA = .35
N_SEEDS = 3
DIRECT = {'alternative_for': 1.0}
SUPPORT = {'uses_technique': .65, 'shared_technique': .5}
NULL_SEEDS = (100, 101, 102, 103, 104)
GRID = ((3,3),(5,5),(10,5))

def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()

def validate_input(q):
    # No task, facts, expected answer, pair ID, or arbitrary metadata accepted.
    if not isinstance(q,dict) or set(q) != {'query_id','text'}:
        raise ValidationError('query input must contain only query_id and text')
    if not isinstance(q['query_id'],str) or not re.fullmatch(r'DEV98-(?:[0-9]{2,}|CUSTOM)',q['query_id']):
        raise ValidationError('development-only query IDs required')
    if not isinstance(q['text'],str) or not q['text'].strip() or len(q['text'])>4000:
        raise ValidationError('query text must be 1-4000 characters')
    return q['text']

def domain(sid):
    return {'TH':'graph_theorems','COMB':'combinatorics','NT':'number_theory',
            'LA':'linear_algebra','PR':'probability'}.get(sid.split('-')[0],'graph_algorithms')

def strata(a,b,t,records):
    d=(domain(a),domain(b))
    if t in SYMMETRIC: d=tuple(sorted(d))
    return t,d,records[a]['task']==records[b]['task']

def stratum_counts(edges,records):
    return Counter(strata(e['source'],e['target'],e['relation'],records) for e in edges)

def constrained_null(edges,records,seed,attempts=1500):
    """Preserve relation-specific degrees and exact domain-pair/same-task strata.
    A frozen stratum is a diagnostic, not successful randomization.
    """
    rng=random.Random(seed); groups=defaultdict(set)
    for e in edges: groups[e['relation']].add(canonical(e['source'],e['target'],e['relation']))
    out=[]; stats={}
    for t,pairs in sorted(groups.items()):
        original=set(pairs); cur=set(pairs); accepted=0
        for _ in range(attempts):
            if len(cur)<2: break
            e,f=rng.sample(sorted(cur),2); a,b=e; c,d=f
            if t in SYMMETRIC:
                if rng.randrange(2): a,b=b,a
                if rng.randrange(2): c,d=d,c
            if len({a,b,c,d})!=4: continue
            g,h=canonical(a,d,t),canonical(c,b,t)
            if g==h or g in cur or h in cur: continue
            if Counter((strata(a,b,t,records),strata(c,d,t,records)))!=Counter((strata(*g,t,records),strata(*h,t,records))):
                continue
            cur.difference_update((e,f));cur.update((g,h));accepted+=1
        stats[t]={'accepted_switches':accepted,'changed_edges':len(cur-original),'edge_count':len(original),
                  'frozen':cur==original}
        out.extend({'edge_id':f'NULL98-{seed}-{t}-{i}','source':a,'target':b,'relation':t,'synthetic':True} for i,(a,b) in enumerate(sorted(cur),1))
    if typed_degrees(edges)!=typed_degrees(out) or stratum_counts(edges,records)!=stratum_counts(out,records):
        raise AssertionError('null control invariant violated')
    return out,stats

# Extra lexical baseline: fixed small stop-list, retaining no/not/without, mathematical terms and numbers.
CONTENT_STOP = frozenset("a an the is are was were be been being of to from by in on at for and or with as it its this that these those i you we they he she me my our your their can could should would will please what which how need find compute give".split())

class ContentBM25:
    def __init__(self,records):
        self.records=records
        self.counts={sid:Counter(t for t in tokenize(document_text(r)) if t not in CONTENT_STOP) for sid,r in records.items()}
        self.lengths={s:sum(c.values()) for s,c in self.counts.items()}
        self.df=Counter(t for c in self.counts.values() for t in c)
        self.n=len(records);self.avg=sum(self.lengths.values())/self.n
    def search(self,text):
        terms=set(tokenize(text))-CONTENT_STOP
        rows=[]
        for sid,c in self.counts.items():
            overlap=sorted(terms&c.keys())
            value=sum(math.log(1+(self.n-self.df[t]+.5)/(self.df[t]+.5))*c[t]*2.2/(c[t]+1.2*(.25+.75*self.lengths[sid]/self.avg)) for t in overlap)
            if value>0:rows.append({'statement_id':sid,'score':value})
        return sorted(rows,key=lambda r:(-r['score'],r['statement_id']))

def normalize_hits(hits,records):
    """Min-max over all corpus scores (missing lexical hits are zero).
    Do not add zero-score lexical records or turn a uniform vector into evidence.
    """
    provided={h['statement_id']:float(h['score']) for h in hits}
    if len(provided)!=len(hits) or not provided.keys()<=records.keys() or any(not math.isfinite(v) or v<0 for v in provided.values()):
        raise ValidationError('invalid base scores')
    if not provided: return {}
    full=[provided.get(s,0.) for s in records]
    lo,hi=min(full),max(full)
    if hi==lo:return {}
    return {s:(v-lo)/(hi-lo) for s,v in provided.items()}

def ordered(scores):
    return sorted(scores,key=lambda s:(-scores[s],s))

def neighbors(edges):
    adj=defaultdict(list)
    for e in edges:
        a,b=e['source'],e['target']
        for u,v,d in ((a,b,'forward'),(b,a,'reverse')):
            if d=='reverse' and e['relation'] not in SYMMETRIC:continue
            adj[u].append({'statement_id':v,'edge_id':e['edge_id'],'relation':e['relation'],'direction':d,'synthetic':e.get('synthetic',False)})
    return adj

def expand(base,records,weights,adj=None,task=False):
    boosts={}; traces={}
    for sid in ordered(base)[:N_SEEDS]:
        if base[sid]<=0: continue
        candidates=([{'statement_id':s,'edge_id':None,'relation':'seed_task','synthetic':False} for s in records if s!=sid and records[s]['task']==records[sid]['task']] if task else adj.get(sid,[]))
        for n in candidates:
            if n['relation'] not in weights: continue
            target=n['statement_id']; score=base[sid]*weights[n['relation']]; tie=(sid,n['edge_id'] or '')
            if score>boosts.get(target,0.) or (score==boosts.get(target,0.) and target in traces and tie<traces[target][0]):
                boosts[target]=score;traces[target]=(tie,dict(n,seed_id=sid))
    vals={s:base.get(s,0.)+ALPHA*boosts.get(s,0.) for s in base.keys()|boosts.keys()}
    return [{'statement_id':s,'score':vals[s],'base_score':base.get(s,0.),'boost':boosts.get(s,0.),'trace':traces.get(s,(None,None))[1]} for s in ordered(vals)]

def baseline(base):
    return [{'statement_id':s,'score':base[s],'base_score':base[s],'boost':0.,'trace':None} for s in ordered(base)]

def route(base,records):
    if not base:return [],None
    task=records[ordered(base)[0]]['task']
    # Task inferred from highest text-retrieved seed; budget may check zero-score peers.
    scores={s:base.get(s,0.) for s,r in records.items() if r['task']==task}
    return baseline(scores),task

def rankings(base,records,variant,adj):
    if variant=='global':return baseline(base),baseline(base),None
    if variant=='task_route':
        ranked,t=route(base,records);return ranked,baseline(base),t
    if variant=='seed_task':return expand(base,records,{'seed_task':1.},task=True),baseline(base),None
    if variant=='flat_noncontrast':
        weights={t:1. for t in DIRECT|SUPPORT}
        joined=expand(base,records,weights,adj=adj)
        return joined,joined,None
    # Typed and constrained-null variants: contrast edges never enter either rank.
    return expand(base,records,DIRECT,adj=adj),expand(base,records,SUPPORT,adj=adj),None

FACT_RULES=[(p,f) for p,f in FACTS if 'compatible_real_linear_system' not in f and p not in ('the graph is connected','the graph is disconnected')]+[
    (r'the undirected graph is connected',{'is_connected':True}),
    (r'the undirected graph is disconnected',{'is_connected':False}),
    (r'n is the number of distinct objects and k is the number selected without replacement',{'selection_n_k_roles':True}),
    (r'n is the integer total and k is the number of labeled integer parts',{'composition_n_k_roles':True}),
    (r'the only restrictions are the total and nonnegative integer parts',{'nonnegative_parts_unrestricted':True}),
    (r'the only restrictions are the total and positive integer parts',{'positive_parts_unrestricted':True}),
    (r'the random variables are on the same probability space',{'common_probability_space_rv_family':True}),
    (r'the graph is a finite undirected forest',{'undirected_acyclic':True}),
    (r'n and k are integers with n >= k >= 1',{'positive_sum_parameters':True}),
    (r'n and k are integers with n >= 0 and k >= 1',{'nonnegative_sum_parameters':True}),
    (r'a dimension-compatible real linear system is given',{'real_matrix_vector_dimensions_match':True})
]

def propose_facts(text,ontology):
    """Conservative controlled clauses only. No automatic use of partly parsed or
    ambiguous text. Goal patterns recognize delimiters only; never route ranking.
    """
    norm=' '.join(text.casefold().replace('–','-').replace('—','-').split())
    if re.search(r'["“”‘’]|\b(?:if|suppose|hypothetically|imagine|unless|might|perhaps|another|different|second (?:graph|matrix|system|object|family)|assume for contradiction)\b',norm):
        return {'status':'clarify_language','facts':{},'used_facts':{},'evidence':[],'unparsed':[norm]}
    clauses=[c.strip() for c in re.split(r';|(?<!\d)\.(?=\s|$)|\?(?=\s|$)',norm) if c.strip()]
    facts={}; evidence=[]; bad=[]; goals=0; conflict=False
    for c in clauses:
        # The key from GOALS is intentionally not retained.
        if any(re.fullmatch(p,c) for p in GOALS.values()):
            goals+=1;continue
        found=next((f for p,f in FACT_RULES if re.fullmatch(p,c)),None)
        if found is None:bad.append(c);continue
        for key,val in found.items():
            evidence.append({'predicate':key,'value':val,'clause':c})
            if key in facts and facts[key] is not val:conflict=True
            facts[key]=val
    try:ontology.closure(facts)
    except ValidationError:conflict=True
    status='conflict' if conflict else 'clarify_language' if bad or goals!=1 else 'controlled_provisional'
    return {'status':status,'facts':facts,'used_facts':facts if status=='controlled_provisional' else {},'evidence':evidence,'unparsed':bad}

def annotate(rank,records,ontology,facts,budget,k):
    # Keep text rank; relevance cannot be inferred from scope. No post-check promotion.
    pool=rank[:budget]
    # Return scope diagnostics for each budgeted candidate; never label as recommendation.
    return [{'rank':i,'statement_id':h['statement_id'],'score':h['score'],'base_score':h['base_score'],
             'boost':h['boost'],'trace':h['trace'],'scope':asdict(ontology.decide(records[h['statement_id']],facts))}
            for i,h in enumerate(pool,1)]

def context_for(base,adj):
    return [dict(n,seed_id=s) for s in ordered(base)[:N_SEEDS] if base[s]>0 for n in adj.get(s,[]) if n['relation']=='contrasts_scope']

def run(queries,ontology,graph,embedder=None,confirmed_facts=None):
    for q in queries:validate_input(q)
    if not queries or len({q['query_id'] for q in queries})!=len(queries):raise ValidationError('empty or duplicate queries')
    if confirmed_facts is not None and (len(queries)!=1 or queries[0]['query_id']!='DEV98-CUSTOM'):
        raise ValidationError('confirmed facts only permitted for a custom single query')
    start=time.perf_counter();records=graph.records;edges=list(graph.edges.values());real_adj=neighbors(edges)
    variants={'global':real_adj,'task_route':real_adj,'seed_task':real_adj,'typed':real_adj,'flat_noncontrast':real_adj}
    controls={}
    for seed in NULL_SEEDS:
        e,stats=constrained_null(edges,records,seed);variants[f'null_{seed}']=neighbors(e);controls[f'null_{seed}']=stats
    lex=LexicalIndex(list(records.values()));content=ContentBM25(records)
    sem=SemanticIndex(list(records.values()),graph,embedder) if embedder is not None else None
    vectors=sem.query_vectors([q['text'] for q in queries]) if sem else [None]*len(queries)
    methods=['bm25','tfidf','bm25_content']+(['semantic'] if sem else [])
    rows=[]; proposals={}; base_infos=[]
    for q,vec in zip(queries,vectors):
        text=q['text'];qid=q['query_id'];prop=propose_facts(text,ontology)
        if confirmed_facts is not None:
            ontology.closure(confirmed_facts);prop['used_facts']=confirmed_facts;prop['status']='user_confirmed_manual'
        proposals[qid]=prop;facts=prop['used_facts']
        for method in methods:
            tick=time.perf_counter()
            raw=sem.semantic(vec) if sem and method=='semantic' else content.search(text) if method=='bm25_content' else lex.search(text,method,len(records))
            base=normalize_hits(raw,records);base_elapsed=time.perf_counter()-tick
            base_infos.append({'query_id':qid,'method':method,'base_candidates':len(base),'base_seconds':base_elapsed})
            for v,adj in variants.items():
                tick=time.perf_counter();dr,sr,pred=rankings(base,records,v,adj);rank_elapsed=time.perf_counter()-tick
                ctx=context_for(base,adj) if v=='typed' else []
                for B,k in GRID:
                    tick=time.perf_counter()
                    direct=annotate(dr,records,ontology,facts,B,k);support=annotate(sr,records,ontology,facts,B,k)
                    # Candidate checks are capped at B per lane, and <=2B total; duplicates are counted as actual calls.
                    rows.append({'query_id':qid,'method':method,'variant':v,'budget_per_lane':B,'k_per_lane':k,'predicted_task':pred,
                       'direct_checked':direct,'support_checked':support,'direct_ids':[h['statement_id'] for h in direct[:k]],'support_ids':[h['statement_id'] for h in support[:k]],
                       'contrast_context':ctx[:k], 'check_calls':len(direct)+len(support),'unique_checked':len({h['statement_id'] for h in direct+support}),
                       'rank_seconds':rank_elapsed,'check_seconds':time.perf_counter()-tick})
    return {'status':'development_only_unjudged','revision':'v099','note':'v099 text-only ranking on a separate revised corpus; scope diagnostics use controlled provisional clauses or explicit custom facts. No role inferred from task name. Neither relevance nor mathematical truth is predicted by a scope match. Each lane has a separate B/k cap. No benchmark labels read.',
      'queries':queries,'fact_mode':'manual_custom' if confirmed_facts is not None else 'controlled_text_provisional',
      'proposals':proposals,'method_count':len(methods),'content_stopwords':sorted(CONTENT_STOP),'variants':list(variants),'grid':GRID,'controls':controls,'base_info':base_infos,'rows':rows,
      'embedding':dict(model=MODEL,digest=embedder.digest,server_version=embedder.version,dimension=sem.dimension,query_instruction=INSTRUCTION,calls=embedder.calls) if sem else None,
      'config':{'alpha':ALPHA,'seeds':N_SEEDS,'direct_weights':DIRECT,'support_weights':SUPPORT,'null_seeds':NULL_SEEDS},'wall_seconds':time.perf_counter()-start}

def summary(result):
    groups=defaultdict(list)
    for r in result['rows']:groups[r['method'],r['variant'],r['budget_per_lane'],r['k_per_lane']].append(r)
    return {'status':result['status'],'revision':result['revision'],'note':result['note'],'queries':len(result['queries']),'runs':len(result['rows']),
       'fact_proposal_statuses':dict(Counter(v['status'] for v in result['proposals'].values())),'controls':result['controls'],'embedding':result['embedding'],
       'groups':[{'method':m,'variant':v,'B':B,'k':k,'queries':len(rows),
        'direct_returned':sum(len(r['direct_ids']) for r in rows),'support_returned':sum(len(r['support_ids']) for r in rows),
        'scope_counts_direct':dict(Counter(h['scope']['status'] for r in rows for h in r['direct_checked'][:k])),
        'scope_counts_support':dict(Counter(h['scope']['status'] for r in rows for h in r['support_checked'][:k])),
        'check_calls':sum(r['check_calls'] for r in rows)} for (m,v,B,k),rows in sorted(groups.items())],
       'wall_seconds':result['wall_seconds']}

def write_json(path,result):
    with Path(path).open('x',encoding='utf8') as f:json.dump(result,f,indent=2,allow_nan=False);f.write('\n')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group(required=True);mode.add_argument('--run',action='store_true');mode.add_argument('--text')
    p.add_argument('--live',action='store_true');p.add_argument('--timeout',type=int,default=300)
    p.add_argument('--confirmed-facts-file',type=Path);p.add_argument('--out',type=Path,required=True);p.add_argument('--summary',type=Path)
    a=p.parse_args()
    try:
        paths=[x for x in (a.out,a.summary) if x is not None]
        if len({x.resolve() for x in paths})!=len(paths) or any(x.exists() for x in paths):raise ValidationError('choose distinct new output paths')
        if a.confirmed_facts_file and a.run:raise ValidationError('manual facts not permitted for batch experiment')
        _,ont,graph=load_revision()
        qs=load_jsonl(DEV,'query_id') if a.run else [{'query_id':'DEV98-CUSTOM','text':a.text}]
        facts=json.loads(a.confirmed_facts_file.read_text(encoding='utf-8-sig')) if a.confirmed_facts_file else None
        result=run(qs,ont,graph,OllamaEmbedder(a.timeout) if a.live else None,facts)
        result['input_sha256']={'revision_manifest':digest(ROOT/'data_revision_v099'/'manifest.json'),'queries':digest(DEV) if a.run else None,'runner':digest(__file__)}
        write_json(a.out,result)
        if a.summary:write_json(a.summary,summary(result))
        print(f"{result['status']}: {len(result['rows'])} unjudged runs -> {a.out}")
    except (OSError,ValueError,TypeError,KeyError) as e:p.exit(2,f'error: {e}\n')

if __name__=='__main__': main()
