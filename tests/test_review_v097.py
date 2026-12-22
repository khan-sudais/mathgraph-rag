import unittest
from mathgraph.checker import ValidationError
from mathgraph.review_v097 import load_revision

class RevisionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest, cls.ontology, cls.graph = load_revision()

    def decide(self, sid, facts):
        return self.ontology.decide(self.graph.records[sid], facts).status

    def test_registry_coverage(self):
        self.assertEqual(len(self.ontology.predicates), 56)
        self.assertEqual(len(self.ontology.rules), 24)

    def test_every_rule_forward(self):
        for p,q,_ in self.ontology.rules:
            with self.subTest(p=p,q=q):
                self.assertIs(self.ontology.closure({p:True})[0][q],True)

    def test_every_rule_contrapositive(self):
        for p,q,_ in self.ontology.rules:
            with self.subTest(p=p,q=q):
                self.assertIs(self.ontology.closure({q:False})[0][p],False)

    def test_every_rule_contradiction(self):
        for p,q,_ in self.ontology.rules:
            with self.subTest(p=p,q=q), self.assertRaises(ValidationError):
                self.ontology.closure({p:True,q:False})

    def test_eleven_conflicting_applicability_cases(self):
        cases=[
            ('COMB-PASCAL',{'interior_n_k_selection':True,'valid_n_k_selection':False}),
            ('COMB-STARS-POS',{'positive_sum_parameters':True,'nonnegative_sum_parameters':False}),
            ('NT-EUCLID',{'positive_integer_pair':True,'integer_pair_not_both_zero':False}),
            ('NT-EXT-EUCLID',{'positive_integer_pair':True,'integer_pair_not_both_zero':False}),
            ('LA-INV',{'real_square_matrix':True,'real_matrix':False}),
            ('LA-DET',{'real_square_matrix':True,'real_matrix':False}),
            ('LA-LS-UNIQUE',{'real_matrix_vector_dimensions_match':True,'full_column_rank':True,'real_matrix':False}),
            ('PR-BIN-MOM',{'iid_bernoulli_trials_interior_p':True,'mutually_independent_rv_family':False}),
            ('NT-EULER',{'prime_modulus':True,'modulus_gt_one':False}),
            ('TH-HALL',{'bipartition_given':True,'bipartite_graph':False}),
            ('TH-PLANAR-EULER',{'plane_embedding_given':True,'planar_graph':False}),
        ]
        for sid,facts in cases:
            with self.subTest(sid=sid),self.assertRaises(ValidationError): self.decide(sid,facts)

    def test_weight_and_vertex_predicate_conflicts(self):
        for facts in [{'equal_positive_weights':True,'real_edge_weights':False},{'at_least_three_vertices':True,'nonempty_graph':False}]:
            with self.subTest(facts=facts),self.assertRaises(ValidationError): self.ontology.closure(facts)

    def test_negative_cycle_does_not_conflate_source_reachability(self):
        facts={'finite_directed_graph':True,'real_edge_weights':True,'valid_source_vertex':True,'no_negative_cycle':False}
        for sid in ('SP-BFS','SP-DIJKSTRA','SP-DAG'):
            with self.subTest(sid=sid): self.assertEqual(self.decide(sid,facts),'guarantee_not_met')
        self.assertEqual(self.decide('SP-BF',facts),'unknown')

    def test_global_no_cycle_does_not_imply_dag(self):
        f,_=self.ontology.closure({'no_negative_cycle':True})
        self.assertNotIn('is_dag',f)
        self.assertNotIn('all_weights_nonnegative',f)

    def test_false_antecedent_does_not_force_conclusion(self):
        f,_=self.ontology.closure({'prime_modulus':False})
        self.assertNotIn('modulus_gt_one',f)

    def test_prime_passes_both_identities(self):
        facts={'integer_base':True,'prime_modulus':True,'base_modulus_coprime':True}
        for sid in ('NT-FERMAT','NT-EULER'): self.assertEqual(self.decide(sid,facts),'supported')

    def test_ambiguous_legacy_predicate_refused(self):
        with self.assertRaises(ValidationError): self.decide('LA-LS',{'compatible_real_linear_system':True})

    def test_inconsistent_dimension_matched_system(self):
        self.assertEqual(self.decide('LA-LS',{'real_matrix_vector_dimensions_match':True}), 'supported')
        self.assertEqual(self.decide('LA-LS-UNIQUE',{'real_matrix_vector_dimensions_match':True}), 'unknown')

    def test_disconnected_planar_bound(self):
        f={'finite_undirected_graph':True,'simple_graph':True,'planar_graph':True,'is_connected':False,'at_least_three_vertices':True}
        self.assertEqual(self.decide('TH-PLANAR-BOUND',f),'supported')
        self.assertEqual(self.decide('TH-PLANAR-EULER',f),'guarantee_not_met')
        f['at_least_three_vertices']=False
        self.assertEqual(self.decide('TH-PLANAR-BOUND',f),'guarantee_not_met')

    def test_euler_simple_scope_remains_explicit(self):
        f={'finite_undirected_graph':True,'simple_graph':False,'nonempty_graph':True,'is_connected':True}
        self.assertEqual(self.decide('TH-EULER-CIRCUIT',f),'guarantee_not_met')

    def test_orientation_exclusive(self):
        with self.assertRaises(ValidationError):
            self.ontology.closure({'finite_directed_graph':True,'finite_undirected_graph':True})

    def test_unknown_remains_unknown(self):
        self.assertEqual(self.ontology.closure({}), ({},[]))
        self.assertEqual(self.decide('SP-DAG',{}),'unknown')

    def test_null_is_derived(self):
        f={'prime_modulus':True,'modulus_gt_one':None}
        result,trace=self.ontology.closure(f)
        self.assertTrue(result['modulus_gt_one'])
        self.assertIsNone(f['modulus_gt_one'])

    def test_invalid_fact_types(self):
        for val in (1,0,'true',[]):
            with self.subTest(val=val),self.assertRaises(ValidationError): self.ontology.closure({'prime_modulus':val})

    def test_revision_edge_repairs(self):
        edges=self.graph.edges
        self.assertNotIn('E083',edges)
        self.assertNotIn('E142',edges)
        self.assertEqual(edges['E161']['relation'],'contrasts_scope')
        for e in ('E028','E029','E084','E089','E092'):
            self.assertEqual(edges[e]['relation'],'contrasts_scope')
        self.assertIn('fresh vertex',edges['E105']['rationale'])
        self.assertEqual(len(edges),153)

    def test_cut_vertex_criterion(self):
        self.assertIn('strictly increases',self.graph.records['CUTVERT-DELETE']['statement'])

    def test_revision_marked_draft(self):
        # Historical benchmark remains untouched; do not access or use its questions.
        self.assertIn('pending_independent_review',self.manifest['status'])

if __name__=='__main__':
    unittest.main()
