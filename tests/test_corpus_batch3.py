import unittest
from pathlib import Path
from mathgraph.corpus_review import validate_batch2, validate_batch3
from mathgraph.checker import decide, closure
from mathgraph.graph import GraphIndex

class Batch3Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report, cls.records, cls.graph=validate_batch3()
        cls.byid=cls.graph.records
    def check(self,sid,facts):
        r=self.byid[sid]
        return decide(r,facts,r['task']).status
    def test_counts(self):
        self.assertEqual((len(self.records),len(self.graph.edges),self.report['sources']),(60,117,44))
        self.assertEqual(self.report['expanded']['isolated_nodes'],[])
    def test_parent_preserved(self):
        _,records,g=validate_batch2()
        self.assertTrue(all(self.byid[r['statement_id']]==r for r in records))
        self.assertTrue(all(self.graph.edges[i]==e for i,e in g.edges.items()))
    def test_no_gold(self):
        self.assertFalse((Path('archive/data_expanded_batch3')/'queries.jsonl').exists())
        self.assertEqual(self.report['status'],'review_only')
    def test_handshaking_scope(self):
        self.assertEqual(self.check('TH-DEG-SUM',{'finite_undirected_graph':True,'simple_graph':True}),'supported')
        self.assertEqual(self.check('TH-DEG-SUM',{'finite_directed_graph':True,'simple_graph':True}),'guarantee_not_met')
    def test_forest_not_tree(self):
        f={'finite_undirected_graph':True,'simple_graph':True,'undirected_acyclic':True,'is_connected':False,'nonempty_graph':True}
        self.assertEqual(self.check('TH-FOREST-COUNT',f),'supported')
        self.assertEqual(self.check('TH-TREE-COUNT',f),'guarantee_not_met')
    def test_characterization_not_assertion(self):
        f={'finite_undirected_graph':True,'simple_graph':True,'nonempty_graph':True,'is_connected':True,'undirected_acyclic':False}
        self.assertEqual(self.check('TH-TREE-CHAR',f),'supported')
        self.assertEqual(self.check('TH-TREE-COUNT',f),'guarantee_not_met')
    def test_planar_bounds(self):
        f={'finite_undirected_graph':True,'simple_graph':True,'nonempty_graph':True,'is_connected':True,'planar_graph':True,'at_least_three_vertices':True,'bipartite_graph':False}
        self.assertEqual(self.check('TH-PLANAR-BOUND',f),'supported')
        self.assertEqual(self.check('TH-PLANAR-BIP',f),'guarantee_not_met')
        self.assertEqual(self.check('TH-PLANAR-EULER',f),'unknown')
    def test_small_graph(self):
        f={'finite_undirected_graph':True,'simple_graph':True,'nonempty_graph':True,'is_connected':True,'planar_graph':True,'at_least_three_vertices':False}
        self.assertEqual(self.check('TH-PLANAR-BOUND',f),'guarantee_not_met')
    def test_matching_partition(self):
        f={'finite_undirected_graph':True,'simple_graph':True,'bipartite_graph':True}
        self.assertEqual(self.check('TH-KONIG',f),'supported')
        self.assertEqual(self.check('TH-HALL',f),'unknown')
        self.assertEqual(self.check('TH-HALL',dict(f,bipartition_given=True)),'supported')
    def test_no_new_inference(self):
        f,_=closure({'planar_graph':True,'bipartite_graph':True})
        self.assertNotIn('simple_graph',f)
        self.assertNotIn('plane_embedding_given',f)
    def test_search(self):
        h=GraphIndex(self.records,self.graph).search('Hall matching criterion',k=5)
        self.assertEqual(h[0]['statement_id'],'TH-HALL')
    def test_record_kind(self):
        self.assertTrue(all(self.byid[i]['record_kind']=='theorem' for i in self.report['batch3_record_ids']))
