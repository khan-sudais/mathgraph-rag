"""Conservative controlled-language fact extraction and scope retrieval (v0.7)."""
import argparse
import json
import re
from pathlib import Path
from .checker import ValidationError, closure, load_corpus, load_jsonl, decide
from .scope_search import ScopeIndex, detect_goal, name_for
from .condition_search import applicability_diagnostics
from .graph import load_graph
from .retrieval import METHODS

# Entire clauses must match. No arbitrary substring claims; no default graph type.
# A None value records explicit uncertainty, not a positive or negative assertion.
RULES = (
    (r'all edges (?:have )?weight 1|all edge weights are equal and positive|equal positive (?:edge )?weights', {'equal_positive_weights': True}),
    (r'unequal nonnegative (?:edge )?weights', {'all_weights_nonnegative': True, 'equal_positive_weights': False}),
    (r'all (?:edge )?weights are nonnegative|nonnegative (?:edge )?weights|no negative edges', {'all_weights_nonnegative': True}),
    (r'negative edges?|(?:there is|the graph has) a negative edge|(?:the graph )?contains negative edges', {'all_weights_nonnegative': False, 'equal_positive_weights': False}),
    (r'(?:a )?directed cycle exists|(?:the graph has|there is) a directed cycle', {'is_dag': False}),
    (r'(?:the graph is (?:a )?)?(?:finite )?(?:dag|directed acyclic graph)', {'is_dag': True}),
    (r'no reachable negative(?:-weight)? cycle|no negative(?:-weight)? cycle reachable from the source|no cycle reachable from a particular source', {'no_reachable_negative_cycle': True}),
    (r'(?:a )?reachable negative(?:-weight)? cycle exists', {'no_reachable_negative_cycle': False}),
    (r'no negative(?:-weight)? cycle anywhere|the graph has no negative(?:-weight)? cycles?', {'no_negative_cycle': True}),
    (r'(?:a )?negative(?:-weight)? cycle (?:exists|somewhere)', {'no_negative_cycle': False}),
    (r'weights unknown|(?:edge )?weights are unknown', {'all_weights_nonnegative': None, 'equal_positive_weights': None}),
    (r'cycle weight status unknown', {'no_negative_cycle': None, 'no_reachable_negative_cycle': None}),
    (r'unknown global negative-cycle status|global negative-cycle status is unknown', {'no_negative_cycle': None}),
    (r'connectivity is unknown', {'is_connected': None}),
    (r'source validity is unspecified', {'valid_source_vertex': None}),
    (r'(?:the graph is )?connected', {'is_connected': True}),
    (r'(?:the graph is )?disconnected', {'is_connected': False}),
    (r'(?:the graph is )?nonempty', {'nonempty_graph': True}),
    (r'(?:the )?edge weights are real|real (?:edge )?weights', {'real_edge_weights': True}),
    (r'(?:the )?source (?:is a valid vertex|exists in the graph)', {'valid_source_vertex': True}),
)
GOALS = (r'single-source shortest (?:distances|paths)', r'all-pairs (?:finite |shortest )?(?:distances|paths)',
         r'reachable vertices', r'(?:a )?topological (?:order|ordering|sort)', r'(?:an? )?mst',
         r'(?:a )?minimum spanning tree', r'(?:a )?spanning tree of minimum weight',
         r'reflexive reachability for every ordered pair', r'strongly connected components', r'(?:ordinary )?connected components')
GOAL = r'(?:find|return|compute) ('+'|'.join(GOALS)+r')'
GRAPH = re.compile(r'(?:a |the )?finite (?P<nonempty>nonempty )?(?P<connected>connected |disconnected )?(?P<kind>directed|undirected|digraph|dag)(?P<real> real-weight)?(?P<noun> graph)?(?P<tail>.*)')


def graph_facts(text):
    m=GRAPH.fullmatch(text)
    if not m: return None
    # "finite directed" alone is incomplete: require graph noun, except DAG/digraph.
    kind=m['kind']; tail=m['tail']
    if kind in ('directed','undirected') and not m['noun']: return None
    suffixes={
        '': {}, ' without conversion': {}, ' without converting it': {},
        ' with real weights': {'real_edge_weights':True},
        ' with real weights, including negatives': {'real_edge_weights':True,'all_weights_nonnegative':False,'equal_positive_weights':False},
        ' with a directed cycle': {'is_dag':False},
        ' of unknown acyclicity': {'is_dag':None},
        ' with negative edges and no negative cycle anywhere': {'all_weights_nonnegative':False,'equal_positive_weights':False,'no_negative_cycle':True},
        ' with a negative cycle somewhere': {'no_negative_cycle':False},
        ' with unknown global negative-cycle status': {'no_negative_cycle':None},
    }
    if tail not in suffixes: return None
    facts={'finite_undirected_graph' if kind=='undirected' else 'finite_directed_graph':True}
    if kind=='dag': facts['is_dag']=True
    if m['nonempty']: facts['nonempty_graph']=True
    if m['connected']: facts['is_connected']=m['connected'].strip()=='connected'
    if m['real']: facts['real_edge_weights']=True
    facts.update(suffixes[tail]); return facts


def parse_clause(clause):
    # A goal may be standalone, or include one fully parsed graph description.
    match=re.fullmatch(GOAL+r'(?:(?: in| of) (.+)| from an existing source in (.+))?',clause)
    if match:
        descriptor=match[2] or match[3]
        facts=graph_facts(descriptor) if descriptor else {}
        if facts is None: return None
        if match[3]: facts['valid_source_vertex']=True
        return facts, 'goal'
    m=re.fullmatch(r'partition (.+) into (strongly connected components|ordinary connected components)',clause)
    if m:
        facts=graph_facts(m[1]); return (facts,'goal') if facts is not None else None
    for pattern, facts in RULES:
        if re.fullmatch(pattern,clause): return dict(facts),'condition'
    descriptor=re.sub(r'^(?:the graph is |given )','',clause)
    facts=graph_facts(descriptor)
    return (facts,'condition') if facts is not None else None


def extract(text):
    if not isinstance(text,str): raise ValidationError('text must be a string')
    # Reject quoted / hypothetical clauses by requiring full matches. Keep original input in result.
    normalized=' '.join(text.casefold().replace('–','-').replace('—','-').split())
    clauses=[c.strip() for c in re.split(r'[.;]+',normalized) if c.strip()]
    facts={}; evidence=[]; unparsed=[]; conflicts=[]; goals=0
    for clause in clauses:
        parsed=parse_clause(clause)
        if parsed is None:
            unparsed.append(clause); continue
        assertions,kind=parsed; goals+=kind=='goal'
        for key,value in assertions.items():
            evidence.append({'predicate':key,'value':value,'clause':clause})
            if key in facts and facts[key] is not value:
                conflicts.append(f'conflicting statements for {key}')
            else: facts[key]=value
    resolved={}; derivations=[]
    if not conflicts:
        try: resolved,derivations=closure(facts)
        except ValidationError as e: conflicts.append(str(e))
    status='conflict' if conflicts else 'unparsed' if unparsed else 'clarify_goal' if goals!=1 or detect_goal(text)['status']!='identified' else 'parsed'
    return {'status':status,'facts':facts,'resolved_facts':resolved,'derivations':derivations,'evidence':evidence,'unparsed_clauses':unparsed,'conflicts':conflicts,'goal_clause_count':goals,'domain_note':'The existing corpus uses DAG as a finite directed acyclic graph. Other graph types need explicit finite descriptors. Unsupported language requires clarification.'}


def search(index,text,method='bm25',k=5,*,graph=False):
    if type(k) is not int or k<=0: raise ValidationError('k must be positive')
    if method not in METHODS: raise ValidationError('unknown retrieval method')
    parsed=extract(text)
    if parsed['status']!='parsed':
        outcome={'conflict':'clarify_conflict','unparsed':'clarify_language','clarify_goal':'clarify_goal'}[parsed['status']]
        return {'text':text,'extraction':parsed,'outcome':outcome,'hits':[],'recommendation_ids':[],'conditional_ids':[],'method':name_for(method,graph,True)+'+natural'}
    result=index.search(text,parsed['facts'],method,k,graph=graph)
    return {**result,'extraction':parsed,'method':result['method']+'+natural'}


def evaluate(index,queries,facts_by_id,gold,k):
    if type(k) is not int or k<=0: raise ValidationError('k must be positive')
    ids={q['query_id'] for q in queries}
    if not queries or len(ids)!=len(queries) or ids!=set(facts_by_id) or ids!=set(gold): raise ValidationError('query IDs do not match')
    runs=[]
    for q in queries:
        qid=q['query_id']; expected,_=closure(facts_by_id[qid]); relevant={sid for sid,r in index.records.items() if r['task']==gold[qid]['task']}
        statuses={sid:decide(index.records[sid],facts_by_id[qid],gold[qid]['task']).status for sid in relevant}
        for method in METHODS:
            for graph in (False,True):
                out=search(index,q['text'],method,k,graph=graph)
                predicted=out['extraction']['resolved_facts']
                known={p:v for p,v in expected.items() if v is not None}; actual={p:v for p,v in predicted.items() if v is not None}
                d=applicability_diagnostics(out['hits'],relevant,statuses,k)
                supported_gold={sid for sid in relevant if statuses[sid]=='supported'}
                recommended=set(out['recommendation_ids'])
                d.update(recommendation_recall=len(recommended & supported_gold)/len(supported_gold) if supported_gold else None, supported_gold_count=len(supported_gold), correct_recommendations=len(recommended & supported_gold), correct_facts=sum(known.get(p) is v for p,v in actual.items()),extra_facts=sum(p not in known for p in actual),contradicted_facts=sum(p in known and known[p] is not v for p,v in actual.items()),missing_facts=sum(p not in actual for p in known),exact_facts=known==actual,incorrect_recommendations=sum(sid not in relevant or statuses.get(sid)!='supported' for sid in out['recommendation_ids']))
                runs.append(dict(out,query_id=qid,diagnostics=d))
    summary={}
    for name in sorted({r['method'] for r in runs}):
        group=[r for r in runs if r['method']==name]; ds=[r['diagnostics'] for r in group]
        summary[name]={'queries':len(group),'parsed_queries':sum(r['extraction']['status']=='parsed' for r in group),'outcomes':{o:sum(r['outcome']==o for r in group) for o in sorted({r['outcome'] for r in group})},'recommendation_count':sum(len(r['recommendation_ids']) for r in group)}
        for key in ('correct_facts','extra_facts','contradicted_facts','missing_facts','exact_facts','incorrect_recommendations','supported_gold_count','correct_recommendations'): summary[name][key]=sum(d[key] for d in ds)
        for key in ('applicable_precision_at_k','applicable_recall_at_k','precision_at_k','recall_at_k','unfilled_at_k','recommendation_recall'):
            vals=[d[key] for d in ds if d[key] is not None]; summary[name][key]=sum(vals)/len(vals) if vals else None
    return {'scope':'Known development text only; manual parser rules designed using these queries. Reference facts may contain assumptions absent from text; extra/missing facts are discrepancies, not necessarily errors. Same-checker applicability proxies.','k':k,'run_count':len(runs),'summary':summary,'runs':runs}


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--data',type=Path,default=Path('archive/data'))
    mode=p.add_mutually_exclusive_group(required=True); mode.add_argument('--text'); mode.add_argument('--query'); mode.add_argument('--evaluate',action='store_true')
    p.add_argument('--method',choices=METHODS,default='bm25'); p.add_argument('--graph',action='store_true'); p.add_argument('--k',type=int,default=5); p.add_argument('--out',type=Path)
    a=p.parse_args()
    try:
        records=load_corpus(a.data); index=ScopeIndex(records,load_graph(a.data,records))
        if a.text is not None: result=search(index,a.text,a.method,a.k,graph=a.graph)
        else:
            qs=load_jsonl(a.data/'retrieval_queries.jsonl','query_id')
            if a.evaluate:
                fs={q['query_id']:q['facts'] for q in load_jsonl(a.data/'query_facts.jsonl','query_id')}; gold={q['query_id']:q for q in load_jsonl(a.data/'queries.jsonl','query_id')}
                result=evaluate(index,qs,fs,gold,a.k)
            else:
                q=next((q for q in qs if q['query_id']==a.query),None)
                if q is None: raise ValidationError('query ID not found')
                result=dict(search(index,q['text'],a.method,a.k,graph=a.graph),query_id=a.query)
        output=json.dumps(result,indent=2,ensure_ascii=True,sort_keys=True)+'\n'
        if a.out: a.out.write_text(output,encoding='utf-8')
        else: print(output,end='')
    except (ValidationError,OSError,ValueError,KeyError,TypeError) as e: p.exit(2,f'error: {e}\n')

if __name__=='__main__': main()
