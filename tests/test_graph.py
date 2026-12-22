import unittest
from pathlib import Path
from mathgraph.checker import load_corpus,load_jsonl,ValidationError
from mathgraph.graph import TypedGraph,GraphIndex,load_graph
from mathgraph.graph_search import evaluate
DATA=Path(__file__).resolve().parents[1]/'archive' / 'data'
class GraphTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records=load_corpus(DATA); cls.edges=load_jsonl(DATA/'edges.jsonl','edge_id'); cls.sources={s['source_id'] for s in load_jsonl(DATA/'sources.jsonl','source_id')}
        cls.graph=load_graph(DATA,cls.records); cls.index=GraphIndex(cls.records,cls.graph)
    def test_graph_counts(self):
        self.assertEqual(self.graph.stats()['nodes'],20); self.assertEqual(self.graph.stats()['edges'],len(self.edges)); self.assertEqual(self.graph.stats()['isolated_nodes'],[])
    def test_symmetric(self):
        self.assertIn('SP-DIJKSTRA',{n['statement_id'] for n in self.graph.neighbors('SP-BFS')}); self.assertIn('SP-BFS',{n['statement_id'] for n in self.graph.neighbors('SP-DIJKSTRA')})
    def test_direction(self):
        self.assertIn('SP-BF',{n['statement_id'] for n in self.graph.neighbors('APSP-JOHNSON')}); self.assertNotIn('APSP-JOHNSON',{n['statement_id'] for n in self.graph.neighbors('SP-BF')})
    def test_bad_node(self):
        with self.assertRaises(ValidationError): self.graph.neighbors('absent')
    def test_bad_edge(self):
        for change in ({'source':'absent'},{'target':self.edges[0]['source']},{'relation':'IMPLIES'},{'source_ids':['absent']}):
            with self.assertRaises(ValidationError): TypedGraph(self.records,[dict(self.edges[0],**change)],self.sources)
    def test_duplicate_edge(self):
        e=self.edges[0]; rev=dict(e,edge_id='new',source=e['target'],target=e['source'])
        with self.assertRaises(ValidationError): TypedGraph(self.records,[e,rev],self.sources)
    def test_empty(self):
        self.assertEqual(self.index.search('zzxxyy'),[])
    def test_invalid_k(self):
        for k in (0,True,-1):
            with self.assertRaises(ValidationError): self.index.search('graph',k=k)
    def test_expansion(self):
        hits=self.index.search('Kruskal',k=5); h={x['statement_id']:x for x in hits}; self.assertEqual(hits[0]['statement_id'],'MST-KRUSKAL'); self.assertEqual(h['MST-PRIM']['lexical_score_normalized'],0); self.assertEqual(h['MST-PRIM']['expansion_trace']['seed_id'],'MST-KRUSKAL')
    def test_k_limit(self): self.assertEqual(len(self.index.search('graph',k=2)),2)
    def test_permutation(self):
        g=TypedGraph(self.records[::-1],self.edges[::-1],self.sources); self.assertEqual(self.index.search('shortest paths'),GraphIndex(self.records[::-1],g).search('shortest paths'))
    def test_no_label_leakage(self):
        rs=[dict(s,task='secret',required_all=[]) for s in self.records]; g=TypedGraph(rs,self.edges,self.sources); self.assertEqual(self.index.search('shortest paths'),GraphIndex(rs,g).search('shortest paths'))
    def test_empty_graph_matches_base(self):
        index=GraphIndex(self.records,TypedGraph(self.records,[],self.sources)); self.assertEqual([h['statement_id'] for h in index.search('graph')],[h['statement_id'] for h in index.lexical.search('graph')])
    def test_batch(self):
        qs=load_jsonl(DATA/'retrieval_queries.jsonl','query_id'); gold={q['query_id']:q for q in load_jsonl(DATA/'queries.jsonl','query_id')}; result=evaluate(self.index,self.records,qs,gold,5); self.assertEqual(len(result['runs']),96); self.assertEqual(len(result['summary']),4)
