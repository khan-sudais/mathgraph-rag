import unittest
from pathlib import Path
from mathgraph.checker import load_corpus, load_jsonl, ValidationError
from mathgraph.graph import load_graph
from mathgraph.condition_search import ConditionIndex, evaluate as baseline_evaluate
from mathgraph.scope_search import ScopeIndex, detect_goal, evaluate

DATA=Path(__file__).resolve().parents[1]/'archive' / 'data'
class ScopeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records=load_corpus(DATA)
        cls.graph=load_graph(DATA,cls.records)
        cls.index=ScopeIndex(cls.records,cls.graph)
        cls.qs=load_jsonl(DATA/'retrieval_queries.jsonl','query_id')
        cls.facts={q['query_id']:q['facts'] for q in load_jsonl(DATA/'query_facts.jsonl','query_id')}
        cls.gold={q['query_id']:q for q in load_jsonl(DATA/'queries.jsonl','query_id')}
        cls.results=evaluate(cls.index,cls.qs,cls.facts,cls.gold,5)
    def run_q(self,qid,**kw):
        q=next(q for q in self.qs if q['query_id']==qid)
        return self.index.search(q['text'],self.facts[qid],**kw)
    def test_known_development_goals(self):
        for q in self.qs:
            self.assertEqual(detect_goal(q['text'])['task'],self.gold[q['query_id']]['task'])
    def test_ambiguous(self):
        r=self.index.search('Find all-pairs distances and a minimum spanning tree',{},graph=True)
        self.assertEqual(r['goal']['status'],'ambiguous'); self.assertEqual(r['hits'],[]); self.assertEqual(r['outcome'],'clarify_goal')
    def test_unrecognized(self):
        r=self.index.search('Kruskal',{},graph=True)
        self.assertEqual(r['outcome'],'clarify_goal'); self.assertEqual(r['recommendation_ids'],[])
    def test_scope_detection_paraphrase(self):
        self.assertEqual(detect_goal('Shortest paths from one source')['task'],'sssp')
        self.assertEqual(detect_goal('Shortest distances between every pair')['task'],'apsp')
    def test_source_specific_not_all_pairs(self):
        self.assertEqual(detect_goal('All-pairs distances; no negative cycle reachable from a source')['task'],'apsp')
    def test_scc_not_components(self):
        self.assertEqual(detect_goal('Find strongly connected components')['task'],'scc')
    def test_q04(self):
        r=self.run_q('Q04',graph=True)
        self.assertEqual(r['recommendation_ids'],['SP-DAG','SP-BF']); self.assertEqual(r['conditional_ids'],[])
        self.assertEqual({h['statement_id'] for h in r['rejected_in_scope']},{'SP-BFS','SP-DIJKSTRA'})
    def test_q22(self):
        r=self.run_q('Q22',graph=True)
        self.assertEqual(r['recommendation_ids'],[]); self.assertEqual(set(r['conditional_ids']),{'APSP-FW','APSP-JOHNSON'})
        self.assertEqual(r['outcome'],'clarify_conditions')
        self.assertTrue(all(h['condition_check']['unknown']==('no_negative_cycle=true',) for h in r['hits']))
    def test_disconnected(self):
        r=self.run_q('Q18',graph=True)
        self.assertEqual(r['outcome'],'no_supported_guarantee'); self.assertEqual(r['hits'],[])
        self.assertEqual(len(r['rejected_in_scope']),3)
    def test_scope_only(self):
        r=self.run_q('Q04',graph=True,conditioned=False)
        self.assertEqual(r['outcome'],'unverified_search'); self.assertEqual(len(r['hits']),4)
        self.assertEqual(r['recommendation_ids'],[])
    def test_candidate_pool_subset(self):
        old=ConditionIndex(self.records,self.graph)
        for q in self.qs:
            for g in (False,True):
                base=old.search(q['text'],self.facts[q['query_id']],k=20,graph=g,conditioned=False)
                r=self.run_q(q['query_id'],graph=g,k=20)
                self.assertTrue({h['statement_id'] for h in r['hits']} <= {h['statement_id'] for h in base['hits']})
    def test_no_gold_leakage(self):
        q=self.qs[:1]; qid=q[0]['query_id']; f={qid:self.facts[qid]}; g={qid:self.gold[qid]}
        a=evaluate(self.index,q,f,g,5); b=evaluate(self.index,q,f,{qid:dict(g[qid],task='different')},5)
        self.assertEqual([r['hits'] for r in a['runs']],[r['hits'] for r in b['runs']])
    def test_legacy_summary(self):
        old=baseline_evaluate(ConditionIndex(self.records,self.graph),self.qs,self.facts,self.gold,5)
        self.assertEqual(old['summary'],{k:self.results['summary'][k] for k in old['summary']})
    def test_metrics_and_counts(self):
        self.assertEqual(self.results['run_count'],384); self.assertEqual(len(self.results['summary']),16)
        for r in self.results['runs']:
            d=r['diagnostics']; self.assertAlmostEqual(sum(d[k] for k in ('applicable_precision_at_k','relevant_guarantee_not_met_at_k','relevant_unknown_at_k','irrelevant_at_k','unfilled_at_k')),1)
    def test_invalid_inputs(self):
        with self.assertRaises(ValidationError): self.index.search('MST',{},k=0)
        with self.assertRaises(ValidationError): self.index.search('MST',{'is_dag':True,'no_negative_cycle':False})
    def test_k(self):
        self.assertEqual(len(self.run_q('Q04',k=1,graph=True)['hits']),1)
    def test_unknown_not_recommended(self):
        r=self.index.search('Find all-pairs distances',{},graph=True)
        self.assertEqual(r['recommendation_ids'],[]); self.assertTrue(r['conditional_ids'])
    def test_no_candidates(self):
        # An explicit goal without any candidates in a deliberately unrelated corpus.
        from mathgraph.graph import TypedGraph
        r=[x for x in self.records if x['task']=='mst']
        index=ScopeIndex(r,TypedGraph(r,[],set()))
        self.assertEqual(index.search('Find all-pairs distances',{},graph=True)['outcome'],'no_candidates')

if __name__=='__main__': unittest.main()
