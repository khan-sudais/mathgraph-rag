import unittest
from pathlib import Path
from mathgraph.corpus_review import validate_batch2, validate
from mathgraph.checker import decide
from mathgraph.graph import GraphIndex

class Batch2Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report,cls.records,cls.graph=validate_batch2()
        cls.byid=cls.graph.records
    def test_counts(self):
        self.assertEqual((len(self.records),len(self.graph.edges),self.report['sources']),(47,94,37))
        self.assertEqual(self.report['expanded']['isolated_nodes'],[])
    def test_parent_preserved(self):
        _,records,g=validate()
        self.assertEqual(len(records),32)
        self.assertTrue(all(self.byid[r['statement_id']]==r for r in records))
        self.assertTrue(all(self.graph.edges[i]==e for i,e in g.edges.items()))
    def test_no_gold(self):
        self.assertFalse((Path('archive/data_expanded_batch2')/'queries.jsonl').exists())
        self.assertEqual(self.report['status'],'review_only')
    def test_negative_cycle_detection_not_distance(self):
        f={'finite_directed_graph':True,'real_edge_weights':True,'valid_source_vertex':True,'no_reachable_negative_cycle':False,'no_negative_cycle':False}
        self.assertEqual(decide(self.byid['NEG-GLOBAL-BF'],f,'global_negative_cycle_test').status,'supported')
        self.assertEqual(decide(self.byid['NEG-SOURCE-BF'],f,'source_negative_cycle_test').status,'supported')
        self.assertEqual(decide(self.byid['SP-BF'],f,'sssp').status,'guarantee_not_met')
    def test_global_does_not_need_source(self):
        f={'finite_directed_graph':True,'real_edge_weights':True}
        self.assertEqual(decide(self.byid['NEG-GLOBAL-BF'],f,'global_negative_cycle_test').status,'supported')
        self.assertEqual(decide(self.byid['NEG-SOURCE-BF'],f,'source_negative_cycle_test').status,'unknown')
    def test_dag_scope(self):
        f={'finite_directed_graph':True,'real_edge_weights':True,'is_dag':False,'valid_source_vertex':True}
        for sid in ['LP-DAG','APSP-DAG','REDUCE-DAG']:
            r=self.byid[sid];self.assertEqual(decide(r,f,r['task']).status,'guarantee_not_met')
        self.assertEqual(decide(self.byid['COND-SCC'],f,'scc_condensation').status,'supported')
    def test_hops_ignore_weights(self):
        f={'finite_undirected_graph':True,'valid_source_vertex':True,'all_weights_nonnegative':False}
        self.assertEqual(decide(self.byid['HOPS-UNDIR-BFS'],f,'single_source_hops').status,'supported')
        self.assertEqual(decide(self.byid['SP-UNDIR-DIJKSTRA'],f,'sssp').status,'guarantee_not_met')
    def test_null_connectivity(self):
        f={'finite_undirected_graph':True,'nonempty_graph':False}
        self.assertEqual(decide(self.byid['CONN-BFS'],f,'undirected_connectivity_test').status,'guarantee_not_met')
        self.assertEqual(decide(self.byid['CUTVERT-DELETE'],f,'articulation_identification').status,'supported')
    def test_new_retrieval(self):
        hits=GraphIndex(self.records,self.graph).search('Global negative-cycle test via a super-source',k=5)
        self.assertIn('NEG-GLOBAL-BF',[h['statement_id'] for h in hits])
    def test_orientation(self):
        f={'finite_undirected_graph':True,'real_edge_weights':True,'valid_source_vertex':True,'all_weights_nonnegative':True}
        self.assertEqual(decide(self.byid['SP-UNDIR-DIJKSTRA'],f,'sssp').status,'supported')
        self.assertEqual(decide(self.byid['SP-DIJKSTRA'],f,'sssp').status,'guarantee_not_met')
