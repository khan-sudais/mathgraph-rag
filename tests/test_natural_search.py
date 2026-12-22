import unittest
from pathlib import Path
from mathgraph.checker import load_corpus, load_jsonl, ValidationError
from mathgraph.graph import load_graph
from mathgraph.scope_search import ScopeIndex
from mathgraph.natural_search import extract, search, evaluate

DATA=Path(__file__).resolve().parents[1]/'archive' / 'data'
class NaturalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        records=load_corpus(DATA); cls.index=ScopeIndex(records,load_graph(DATA,records))
        cls.qs=load_jsonl(DATA/'retrieval_queries.jsonl','query_id')
        cls.facts={q['query_id']:q['facts'] for q in load_jsonl(DATA/'query_facts.jsonl','query_id')}
        cls.gold={q['query_id']:q for q in load_jsonl(DATA/'queries.jsonl','query_id')}
    def run_q(self,qid):
        return search(self.index,next(q['text'] for q in self.qs if q['query_id']==qid),graph=True)
    def test_q04(self):
        r=self.run_q('Q04'); self.assertEqual(set(r['recommendation_ids']),{'SP-DAG','SP-BF'}); self.assertFalse(r['extraction']['facts']['all_weights_nonnegative'])
    def test_q22(self):
        r=self.run_q('Q22'); self.assertEqual(r['outcome'],'clarify_conditions'); self.assertEqual(set(r['conditional_ids']),{'APSP-FW','APSP-JOHNSON'})
        self.assertIsNone(r['extraction']['resolved_facts']['no_negative_cycle'])
    def test_q18(self):
        self.assertEqual(self.run_q('Q18')['outcome'],'no_supported_guarantee')
    def test_missing_graph_type(self):
        for qid in ('Q01','Q02','Q03','Q05'):
            r=self.run_q(qid); self.assertNotIn('finite_directed_graph',r['extraction']['resolved_facts']); self.assertEqual(r['recommendation_ids'],[])
    def test_fully_stated(self):
        r=search(self.index,'Find single-source shortest distances in a finite directed graph. All edge weights are nonnegative.',graph=True)
        self.assertIn('SP-DIJKSTRA',r['recommendation_ids']); self.assertIn('SP-BF',r['recommendation_ids'])
    def test_negative_not_nonnegative(self):
        r=extract('Find single-source shortest distances. Negative edge. DAG.')
        self.assertIs(r['facts']['all_weights_nonnegative'],False)
    def test_conflict_direct(self):
        r=search(self.index,'Find single-source shortest distances. Negative edge. All edge weights are nonnegative. DAG.')
        self.assertEqual(r['outcome'],'clarify_conflict'); self.assertEqual(r['recommendation_ids'],[])
    def test_conflict_inferred(self):
        r=search(self.index,'Find all-pairs distances. DAG. Negative cycle exists.')
        self.assertEqual(r['outcome'],'clarify_conflict')
    def test_conflict_graph_types(self):
        self.assertEqual(extract('Find reachable vertices. Finite undirected graph. DAG.')['status'],'conflict')
    def test_unsupported_negation(self):
        for c in ('The graph is not a DAG','It is not true that all edge weights are nonnegative','No evidence that the graph is connected'):
            r=search(self.index,'Find single-source shortest distances. '+c+'.'); self.assertEqual(r['outcome'],'clarify_language'); self.assertFalse(r['recommendation_ids'])
    def test_hypothetical(self):
        r=search(self.index,'Find single-source shortest distances. If the graph is a DAG, use relaxation.'); self.assertEqual(r['outcome'],'clarify_language')
    def test_quoted(self):
        r=search(self.index,'Find single-source shortest distances. "DAG".'); self.assertEqual(r['outcome'],'clarify_language')
    def test_unparsed_blocks_partial(self):
        r=search(self.index,'Find single-source shortest distances. DAG. Some other restriction applies.'); self.assertEqual(r['outcome'],'clarify_language'); self.assertEqual(r['hits'],[])
    def test_no_goal(self):
        self.assertEqual(search(self.index,'DAG.')['outcome'],'clarify_goal')
    def test_multiple_goals(self):
        self.assertEqual(search(self.index,'Find all-pairs distances. Find a minimum spanning tree.')['outcome'],'clarify_goal')
    def test_empty(self):
        self.assertEqual(search(self.index,'')['outcome'],'clarify_goal')
    def test_invalid(self):
        for kw in ({'k':0},{'method':'bad'}):
            with self.assertRaises(ValidationError): search(self.index,'DAG',**kw)
        with self.assertRaises(ValidationError): extract(None)
    def test_source_scope(self):
        r=extract('Find all-pairs distances. No reachable negative cycle.')
        self.assertTrue(r['facts']['no_reachable_negative_cycle']); self.assertNotIn('no_negative_cycle',r['resolved_facts'])
    def test_unknown_not_false(self):
        r=extract('Find a minimum spanning tree. Connectivity is unknown.')
        self.assertIsNone(r['facts']['is_connected'])
    def test_evidence(self):
        r=extract('Find reachable vertices from an existing source in a finite directed graph.')
        self.assertTrue(r['facts']['valid_source_vertex']); self.assertEqual({e['predicate'] for e in r['evidence']},set(r['facts']))
    def test_batch(self):
        r=evaluate(self.index,self.qs,self.facts,self.gold,5); self.assertEqual(r['run_count'],96); self.assertEqual(len(r['summary']),4)
        for s in r['summary'].values(): self.assertEqual(s['queries'],24); self.assertEqual(s['incorrect_recommendations'],0)
    def test_no_reference_fact_leakage(self):
        q=self.qs[:1]; qid=q[0]['query_id']; g={qid:self.gold[qid]}
        a=evaluate(self.index,q,{qid:self.facts[qid]},g,5); b=evaluate(self.index,q,{qid:{}},g,5)
        self.assertEqual([r['hits'] for r in a['runs']],[r['hits'] for r in b['runs']])
        self.assertEqual([r['extraction'] for r in a['runs']],[r['extraction'] for r in b['runs']])
    def test_no_gold_task_leakage(self):
        q=self.qs[:1]; qid=q[0]['query_id']; f={qid:self.facts[qid]}; g={qid:self.gold[qid]}
        a=evaluate(self.index,q,f,g,5); b=evaluate(self.index,q,f,{qid:dict(g[qid],task='other')},5)
        self.assertEqual([r['hits'] for r in a['runs']],[r['hits'] for r in b['runs']])
