import unittest
from mathgraph.expanded_extract import propose, GOALS, FACTS
from mathgraph.expanded_dashboard import ExpandedDashboard
from mathgraph.checker import PREDICATES, ValidationError

class ProposalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.app=ExpandedDashboard()
    def test_registry(self):
        self.assertTrue(set(GOALS)<=set(self.app.tasks))
        self.assertTrue(all(set(f)<=PREDICATES for _,f in FACTS))
    def test_graph(self):
        p=propose('A finite directed graph; edge weights are equal and positive; the source vertex is valid; find single-source shortest paths')
        self.assertEqual(p['status'],'review_required');self.assertEqual(p['task'],'sssp')
        self.assertTrue(p['resolved_facts']['no_reachable_negative_cycle']);self.assertNotIn('is_dag',p['resolved_facts'])
        self.assertTrue(p['requires_confirmation'])
    def test_planar(self):
        p=propose('A finite connected simple undirected planar graph; the graph has two vertices; give an edge upper bound')
        self.assertEqual(p['task'],'planar_edge_bound');self.assertIs(p['facts']['at_least_three_vertices'],False)
    def test_counting(self):
        p=propose('Count unordered selections; n and k are integers with 0 < k < n')
        self.assertEqual(p['status'],'review_required');self.assertTrue(p['facts']['interior_n_k_selection'])
    def test_number_theory(self):
        p=propose('Simplify modular powers; the base is an integer; the modulus is an integer greater than one; the modulus is composite; the base and modulus are coprime')
        self.assertEqual(p['status'],'review_required');self.assertFalse(p['facts']['prime_modulus'])
    def test_linear_algebra(self):
        p=propose('A compatible real linear system is given. The matrix does not have full column rank. Find a least-squares solution.')
        self.assertEqual(p['status'],'review_required');self.assertFalse(p['facts']['full_column_rank'])
    def test_probability(self):
        p=propose('A real random variable with finite second moment is given; the threshold is positive; give a centered deviation bound')
        self.assertEqual(p['task'],'centered_deviation_bound');self.assertEqual(len(p['evidence']),2)
    def test_missing(self):
        p=propose('Give a centered deviation bound');self.assertEqual(p['facts'],{});self.assertEqual(p['status'],'review_required')
    def test_unparsed(self):
        p=propose('Find single-source shortest paths; edge weights are not necessarily positive');self.assertEqual(p['status'],'clarify_language');self.assertEqual(p['facts'],{})
    def test_conditional_and_quotes(self):
        for text in ('If the graph is connected; find a minimum spanning tree','"the modulus is prime"; simplify modular powers','Perhaps; the modulus is prime; simplify modular powers'):
            p=propose(text);self.assertEqual(p['status'],'clarify_language');self.assertEqual(p['facts'],{})
    def test_conflict(self):
        for text in ('The modulus is prime; the modulus is composite; simplify modular powers','A finite directed graph; a finite undirected graph; find single-source shortest paths','Edge weights are nonnegative; there is a negative cycle anywhere; find single-source shortest paths'):
            self.assertEqual(propose(text)['status'],'conflict')
    def test_multigoal(self):
        self.assertEqual(propose('Find single-source shortest paths; compute all-pairs shortest paths')['status'],'clarify_goal')
    def test_no_goal(self):
        self.assertEqual(propose('The modulus is prime')['status'],'clarify_goal')
    def test_invalid(self):
        for text in ('',None,'x'*4001):
            with self.assertRaises(ValidationError):propose(text)
        with self.assertRaises(ValidationError):self.app.dispatch('/api/propose',{'text':'find single-source shortest paths','facts':{}})
    def test_api_confirmation(self):
        p=self.app.dispatch('/api/propose',{'text':'A real random variable with finite second moment is given; the threshold is positive; give a centered deviation bound'})
        self.assertNotIn('variants',p)
        r=self.app.dispatch('/api/search',dict(text='centered deviation bound',task=p['task'],facts=p['facts'],method='bm25',budget=5,k=5))
        self.assertEqual(r['variants']['task_lookup']['provisional_supported_ids'],['PR-CHEB'])
    def test_confirm_missing(self):
        p=propose('Give a centered deviation bound');r=self.app.dispatch('/api/search',dict(text='centered deviation bound',task=p['task'],facts=p['facts'],method='bm25',budget=5,k=5))
        self.assertEqual(r['variants']['task_lookup']['provisional_supported_ids'],[])
