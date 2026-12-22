"""Goal-aware retrieval with explicit abstention; development heuristic, not a learned classifier."""
import argparse
import json
from pathlib import Path
import re
from .checker import ValidationError, load_corpus, load_jsonl, decide
from .condition_search import ConditionIndex, applicability_diagnostics, evaluate as old_evaluate, STATUS_ORDER
from .graph import load_graph
from .retrieval import METHODS

# Explicit goal phrases, not query IDs or evaluation labels. No fallback to a guess.
GOAL_PATTERNS = {
    'sssp': (r'\bsingle[ -]source shortest (?:paths?|distances?)\b', r'\bshortest (?:paths?|distances?) from (?:one|a|the|a single) (?:source|vertex|node)\b'),
    'apsp': (r'\ball[ -]pairs? (?:(?:shortest|finite) )?(?:paths?|distances?)\b', r'\bshortest (?:paths?|distances?) between every pair\b'),
    'reachability': (r'\breachable vertices\b', r'\bvertices reachable from\b', r'\breachability from (?:one|a|the) (?:source|vertex|node)\b'),
    'topological_order': (r'\btopological (?:order(?:ing)?|sort(?:ing)?)\b',),
    'scc': (r'\bstrongly connected components\b', r'\bstrong[ -]components?\b', r'\bsccs?\b'),
    'components': (r'\bordinary (?:undirected[ -])?(?:connected[ -])?components?\b', r'\bundirected[ -]components?\b', r'\b(?<!strongly )connected components\b'),
    'mst': (r'\bmst\b', r'\bminimum[ -](?:weight[ -])?spanning tree\b', r'\bspanning tree of minimum weight\b'),
    'transitive_closure': (r'\btransitive closure\b', r'\breflexive reachability\b', r'\breachability (?:for|between) every (?:ordered )?pair\b', r'\bdirected[ -]graph closure\b'),
}


def detect_goal(text):
    if not isinstance(text, str):
        raise ValidationError('text must be a string')
    # Treat all matching goals as candidates; do not silently choose among them.
    normalized = ' '.join(text.casefold().replace('–','-').replace('—','-').split())
    matches = {task: sorted({m.group(0) for pattern in patterns for m in re.finditer(pattern, normalized)})
               for task, patterns in GOAL_PATTERNS.items()}
    matches = {task: terms for task, terms in matches.items() if terms}
    return {'status': 'identified' if len(matches)==1 else 'ambiguous' if matches else 'unrecognized',
            'task': next(iter(matches)) if len(matches)==1 else None, 'matched_phrases': matches}


def name_for(method, graph, conditioned):
    return method + ('+graph' if graph else '') + '+scope' + ('+conditions' if conditioned else '')


class ScopeIndex(ConditionIndex):
    def search(self, text, facts, method='bm25', k=5, *, graph=False, conditioned=True):
        if type(k) is not int or k<=0:
            raise ValidationError('k must be positive')
        # Same candidate pool, same facts and base ranks as v0.5. No gold query task.
        base = super().search(text, facts, method, len(self.records), graph=graph, conditioned=False)
        goal = detect_goal(text)
        same = [h for h in base['hits'] if h['candidate_task']==goal['task']]
        rejected = [h for h in same if h['condition_check']['status']=='guarantee_not_met']
        if conditioned:
            eligible = [h for h in same if h['condition_check']['status']!='guarantee_not_met']
            eligible.sort(key=lambda h:(STATUS_ORDER[h['condition_check']['status']],h['base_rank']))
        else:
            eligible = same
        hits = eligible[:k]
        # Unknown conditions are only suggestions for further checking, never recommendations.
        supported = [h['statement_id'] for h in hits if h['condition_check']['status']=='supported'] if conditioned else []
        unknown = [h['statement_id'] for h in hits if h['condition_check']['status']=='unknown'] if conditioned else []
        outcome = ('clarify_goal' if goal['status']!='identified' else
                   'no_candidates' if not same else 'unverified_search' if not conditioned else
                   'supported' if supported else 'clarify_conditions' if unknown else 'no_supported_guarantee')
        return {**base, 'method':name_for(method,graph,conditioned), 'goal':goal,
                'scope_candidate_count':len(same), 'scope_excluded_count':len(base['hits'])-len(same),
                'rejected_in_scope':rejected if conditioned else [], 'hits':hits,
                'recommendation_ids':supported,'conditional_ids':unknown,'outcome':outcome,
                'note':'Rule-based goal detection over text. Supported means only the encoded sufficient conditions are satisfied. Unknown results require clarification; not a mathematical proof.'}


def evaluate(index, queries, facts_by_id, gold, k):
    # Reproduce all previous methods without dispatching to the new ranking override.
    old = old_evaluate(ConditionIndex(list(index.records.values()),index.index.graph), queries, facts_by_id,gold,k)
    runs = list(old['runs']); summary = dict(old['summary'])
    new_runs=[]
    for q in queries:
        qid=q['query_id']; facts=facts_by_id[qid]
        outputs=[index.search(q['text'],facts,m,k,graph=g,conditioned=c) for m in METHODS for g in (False,True) for c in (False,True)]
        relevant={sid for sid,r in index.records.items() if r['task']==gold[qid]['task']}
        statuses={sid:decide(index.records[sid],facts,gold[qid]['task']).status for sid in relevant}
        for out in outputs:
            d=applicability_diagnostics(out['hits'],relevant,statuses,k)
            rec=out['recommendation_ids']
            d.update(goal_correct=out['goal']['task']==gold[qid]['task'], goal_identified=out['goal']['status']=='identified',
                     recommendation_count=len(rec), incorrect_recommendations=sum(sid not in relevant or statuses.get(sid)!='supported' for sid in rec),
                     conditional_count=len(out['conditional_ids']))
            new_runs.append(dict(out,query_id=qid,diagnostics=d))
    for name in sorted({r['method'] for r in new_runs}):
        ds=[r['diagnostics'] for r in new_runs if r['method']==name]
        keys=('precision_at_k','recall_at_k','reciprocal_rank_at_k','applicable_precision_at_k','applicable_recall_at_k','applicable_rr_at_k','relevant_guarantee_not_met_at_k','relevant_unknown_at_k','irrelevant_at_k','unfilled_at_k','all_candidate_guarantee_not_met_at_k','returned')
        s={}
        for key in keys:
            vals=[d[key] for d in ds if d[key] is not None]; s[key]=sum(vals)/len(vals) if vals else None
        for key in ('queries_with_supported_gold','queries_with_supported_hit','top1_supported_but_other_task_queries'):
            field={'queries_with_supported_gold':'has_supported_gold','queries_with_supported_hit':'supported_hit','top1_supported_but_other_task_queries':'top1_supported_but_other_task'}[key]
            s[key]=sum(d[field] for d in ds)
        for key in ('goal_correct','goal_identified','recommendation_count','incorrect_recommendations','conditional_count'):
            s[key]=sum(d[key] for d in ds)
        s['queries_with_recommendations']=sum(d['recommendation_count']>0 for d in ds)
        summary[name]=s
    return {**old,'scope':'Development proxy only. Goal patterns authored with knowledge of development set; same checker generates applicability labels. No independent generalization claim.',
            'run_count':len(runs)+len(new_runs),'summary':summary,'runs':runs+new_runs,
            'new_parameters':{'goal_patterns':GOAL_PATTERNS,'scope_gate':'exactly one detected goal','condition_policy':'exclude contradicted, retain unknown separately, recommend supported only'}}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data',type=Path,default=Path('archive/data'))
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--query'); mode.add_argument('--text'); mode.add_argument('--evaluate',action='store_true')
    p.add_argument('--facts-file',type=Path); p.add_argument('--method',choices=METHODS,default='bm25')
    p.add_argument('--graph',action='store_true'); p.add_argument('--scope-only',action='store_true')
    p.add_argument('--k',type=int,default=5); p.add_argument('--out',type=Path)
    a=p.parse_args()
    try:
        if a.k<=0: raise ValidationError('k must be positive')
        if a.facts_file and a.text is None: raise ValidationError('--facts-file requires --text')
        records=load_corpus(a.data); index=ScopeIndex(records,load_graph(a.data,records))
        if a.text is not None:
            facts=json.loads(a.facts_file.read_text(encoding='utf-8')) if a.facts_file else {}
            result=index.search(a.text,facts,a.method,a.k,graph=a.graph,conditioned=not a.scope_only)
        else:
            qs=load_jsonl(a.data/'retrieval_queries.jsonl','query_id')
            fs={q['query_id']:q['facts'] for q in load_jsonl(a.data/'query_facts.jsonl','query_id')}
            if a.evaluate:
                result=evaluate(index,qs,fs,{q['query_id']:q for q in load_jsonl(a.data/'queries.jsonl','query_id')},a.k)
            else:
                q=next((q for q in qs if q['query_id']==a.query),None)
                if q is None or a.query not in fs: raise ValidationError('query ID not found')
                result=dict(index.search(q['text'],fs[a.query],a.method,a.k,graph=a.graph,conditioned=not a.scope_only),query_id=a.query)
        output=json.dumps(result,indent=2,ensure_ascii=True,sort_keys=True)+'\n'
        if a.out: a.out.write_text(output,encoding='utf-8')
        else: print(output,end='')
    except (ValidationError,OSError,KeyError,TypeError,ValueError) as e: p.exit(2,f'error: {e}\n')

if __name__=='__main__': main()
