import unittest
from pathlib import Path
from mathgraph.corpus_review import validate_batch4, validate_batch5
from mathgraph.checker import decide, closure
from mathgraph.graph import GraphIndex

class Batch5Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report, cls.records, cls.graph = validate_batch5()
        cls.byid = cls.graph.records
    def check(self, sid, facts):
        r=self.byid[sid]
        return decide(r,facts,r['task']).status
    def test_counts(self):
        self.assertEqual((len(self.records),len(self.graph.edges),self.report['sources']),(100,162,73))
        self.assertEqual(self.report['expanded']['isolated_nodes'],[])
    def test_parent_preserved(self):
        _, old, g=validate_batch4()
        self.assertTrue(all(self.byid[r['statement_id']]==r for r in old))
        self.assertTrue(all(self.graph.edges[i]==e for i,e in g.edges.items()))
    def test_no_gold(self):
        self.assertEqual({p.name for p in Path('archive/data_expanded_batch5').iterdir()},{'manifest.json','statements.jsonl','sources.jsonl','edges.jsonl'})
    def test_rank_rectangular(self):
        f={'real_matrix':True,'real_square_matrix':False}
        self.assertEqual(self.check('LA-RANK',f),'supported')
        self.assertEqual(self.check('LA-INV',f),'guarantee_not_met')
    def test_invertibility_criterion(self):
        self.assertEqual(self.check('LA-DET',{'real_square_matrix':True}),'supported')
        self.assertIn('iff',self.byid['LA-DET']['conclusion'])
    def test_affine_requires_particular_solution(self):
        f={'compatible_real_linear_system':True}
        self.assertEqual(self.check('LA-CONSIST',f),'supported')
        self.assertEqual(self.check('LA-AFFINE',f),'unknown')
    def test_diagonalization_scope(self):
        f={'real_square_matrix':True,'n_distinct_real_eigenvalues':False}
        self.assertEqual(self.check('LA-DIAG',f),'supported')
        self.assertEqual(self.check('LA-DISTINCT',f),'guarantee_not_met')
    def test_negative_power_not_supported(self):
        self.assertEqual(self.check('LA-POWER',{'real_square_matrix':True,'valid_real_diagonalization':True,'nonnegative_integer_exponent':False}),'guarantee_not_met')
    def test_projection_basis(self):
        f={'euclidean_subspace_vector':True}
        self.assertEqual(self.check('LA-PROJ',f),'supported')
        self.assertEqual(self.check('LA-ORTH-PROJ',f),'unknown')
    def test_least_squares_rank_deficient(self):
        f={'compatible_real_linear_system':True,'full_column_rank':False}
        self.assertEqual(self.check('LA-LS',f),'supported')
        self.assertEqual(self.check('LA-LS-UNIQUE',f),'guarantee_not_met')
    def test_zero_conditioning(self):
        f={'event_pair':True,'positive_conditioning_probability':False}
        self.assertEqual(self.check('PR-COND',f),'guarantee_not_met')
        self.assertEqual(self.check('PR-IND',f),'supported')
    def test_bayes_extra_requirement(self):
        f={'event_pair':True,'positive_conditioning_probability':True,'positive_target_probability':False}
        self.assertEqual(self.check('PR-COND',f),'supported')
        self.assertEqual(self.check('PR-BAYES',f),'guarantee_not_met')
    def test_union_not_exact(self):
        self.assertEqual(decide(self.byid['PR-UNION'],{'finite_event_family':True},'union_probability_exact').status,'not_relevant')
    def test_variance_independence(self):
        f={'finite_integrable_rv_family':True,'finite_second_moment_rv_family':True,'mutually_independent_rv_family':False}
        self.assertEqual(self.check('PR-LINEAR',f),'supported')
        self.assertEqual(self.check('PR-VAR-IND',f),'guarantee_not_met')
    def test_tail_conditions(self):
        f={'nonnegative_integrable_rv':False,'real_rv_finite_second_moment':True,'positive_threshold':True}
        self.assertEqual(self.check('PR-MARKOV',f),'guarantee_not_met')
        self.assertEqual(self.check('PR-CHEB',f),'supported')
    def test_binomial_requires_iid(self):
        self.assertEqual(self.check('PR-BIN-PMF',{}),'unknown')
        self.assertEqual(self.check('PR-BIN-MOM',{'iid_bernoulli_trials_interior_p':False}),'guarantee_not_met')
    def test_no_new_inference(self):
        f,t=closure({'real_square_matrix':True,'finite_second_moment_rv_family':True})
        self.assertNotIn('real_matrix',f)
        self.assertNotIn('finite_integrable_rv_family',f)
        self.assertEqual(t,[])
    def test_exact_retrieval(self):
        g=GraphIndex(self.records,self.graph)
        self.assertEqual(g.search('Rank-nullity theorem')[0]['statement_id'],'LA-RANK')
        self.assertEqual(g.search('Chebyshev inequality for centered deviations')[0]['statement_id'],'PR-CHEB')
    def test_record_kinds(self):
        self.assertEqual(sum(self.byid[i]['record_kind']=='theorem' for i in self.report['batch5_record_ids']),24)
