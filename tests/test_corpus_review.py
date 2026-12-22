import unittest,json
from pathlib import Path
from mathgraph.corpus_review import validate
from mathgraph.checker import decide, load_corpus
from mathgraph.graph import GraphIndex

class CorpusReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report,cls.records,cls.graph=validate();cls.byid={r['statement_id']:r for r in cls.records}
    def test_counts(self):
        self.assertEqual((len(self.records),len(self.graph.edges),self.report['sources']),(32,58,25))
        self.assertEqual(self.report['expanded']['isolated_nodes'],[])
    def test_baseline_unchanged(self):
        self.assertEqual(self.report['baseline']['nodes'],20)
        self.assertEqual(self.report['baseline']['edges'],31)
        self.assertEqual(len(self.report['revised_records']),5)
    def test_no_expansion_gold(self):
        self.assertFalse((Path('archive/data_expanded')/'queries.jsonl').exists())
        self.assertEqual(self.report['independent_review'],'pending')
    def test_disconnected_forest(self):
        facts={'finite_undirected_graph':True,'real_edge_weights':True,'is_connected':False,'nonempty_graph':True}
        self.assertEqual(decide(self.byid['MSF-KRUSKAL'],facts,'min_spanning_forest').status,'supported')
        self.assertEqual(decide(self.byid['MST-KRUSKAL'],facts,'mst').status,'guarantee_not_met')
        self.assertEqual(decide(self.byid['MAXSF-KRUSKAL'],facts,'min_spanning_forest').status,'not_relevant')
    def test_source_missing(self):
        facts={'is_dag':True,'real_edge_weights':True}
        self.assertEqual(decide(self.byid['SP-DAG'],facts,'sssp').status,'unknown')
        facts['valid_source_vertex']=True
        self.assertEqual(decide(self.byid['SP-DAG'],facts,'sssp').status,'supported')
    def test_cycle_decision(self):
        facts={'finite_directed_graph':True,'is_dag':False}
        self.assertEqual(decide(self.byid['DCYCLE-KAHN'],facts,'directed_cycle_test').status,'supported')
        self.assertEqual(decide(self.byid['TOPO-KAHN'],facts,'topological_order').status,'guarantee_not_met')
    def test_alternative_edges_scope(self):
        for e in self.graph.edges.values():
            if e['relation']=='alternative_for': self.assertEqual(self.byid[e['source']]['task'],self.byid[e['target']]['task'])
    def test_review_retrieval(self):
        hits=GraphIndex(self.records,self.graph).search('Boolean Warshall reflexive closure',k=5)
        self.assertIn('TC-WARSHALL',[r['statement_id'] for r in hits])
