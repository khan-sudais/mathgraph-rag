import unittest
from pathlib import Path
from mathgraph.corpus_review import validate_batch3, validate_batch4
from mathgraph.checker import decide, closure, RULES
from mathgraph.graph import GraphIndex

class Batch4Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report, cls.records, cls.graph = validate_batch4()
        cls.byid = cls.graph.records
    def check(self, sid, facts):
        r = self.byid[sid]
        return decide(r, facts, r['task']).status
    def test_counts(self):
        self.assertEqual((len(self.records),len(self.graph.edges),self.report['sources']),(76,135,56))
        self.assertEqual(self.report['expanded']['isolated_nodes'],[])
    def test_parent_preserved(self):
        _, old, g = validate_batch3()
        self.assertTrue(all(self.byid[r['statement_id']]==r for r in old))
        self.assertTrue(all(self.graph.edges[i]==e for i,e in g.edges.items()))
    def test_no_gold(self):
        self.assertEqual(set(p.name for p in Path('archive/data_expanded_batch4').iterdir()), {'manifest.json','statements.jsonl','sources.jsonl','edges.jsonl'})
        self.assertEqual(self.report['status'],'review_only')
    def test_ordering_scope(self):
        f={'valid_n_k_selection':True}
        self.assertEqual(self.check('COMB-CHOOSE',f),'supported')
        self.assertEqual(self.check('COMB-PERM',f),'supported')
        self.assertEqual(decide(self.byid['COMB-PERM'],f,'unordered_selection_count').status,'not_relevant')
    def test_pascal_interior(self):
        self.assertEqual(self.check('COMB-PASCAL',{'valid_n_k_selection':True}),'unknown')
        self.assertEqual(self.check('COMB-PASCAL',{'interior_n_k_selection':False}),'guarantee_not_met')
    def test_stars_scope(self):
        f={'nonnegative_sum_parameters':True,'positive_sum_parameters':False}
        self.assertEqual(self.check('COMB-STARS-NONNEG',f),'supported')
        self.assertEqual(self.check('COMB-STARS-POS',f),'guarantee_not_met')
    def test_surjection_scope(self):
        self.assertEqual(self.check('COMB-SURJ',{'positive_finite_set_sizes':True}),'supported')
        self.assertEqual(self.check('COMB-SURJ',{}),'unknown')
    def test_dio_criterion_not_existence(self):
        self.assertEqual(self.check('NT-DIO',{'integer_pair_not_both_zero':True,'integer_rhs':True}),'supported')
        self.assertIn('iff',self.byid['NT-DIO']['conclusion'])
    def test_inverse_non_coprime(self):
        f={'integer_base':True,'modulus_gt_one':True,'base_modulus_coprime':False}
        self.assertEqual(self.check('NT-INVERSE',f),'supported')
        self.assertEqual(self.check('NT-EULER',f),'guarantee_not_met')
    def test_crt_requires_pairwise(self):
        f={'integer_congruence_system':True}
        self.assertEqual(self.check('NT-CRT',f),'unknown')
        self.assertEqual(self.check('NT-CRT',dict(f,pairwise_coprime_moduli=False)),'guarantee_not_met')
        self.assertEqual(self.check('NT-CRT',dict(f,pairwise_coprime_moduli=True)),'supported')
    def test_fermat_vs_euler(self):
        f={'integer_base':True,'modulus_gt_one':True,'base_modulus_coprime':True,'prime_modulus':False}
        self.assertEqual(self.check('NT-EULER',f),'supported')
        self.assertEqual(self.check('NT-FERMAT',f),'guarantee_not_met')
    def test_no_new_inference(self):
        f,t=closure({'prime_modulus':True,'positive_integer_pair':True})
        self.assertNotIn('base_modulus_coprime',f)
        self.assertNotIn('integer_pair_not_both_zero',f)
        self.assertEqual(t,[])
    def test_exact_retrieval(self):
        g=GraphIndex(self.records,self.graph)
        self.assertEqual(g.search('Chinese remainder theorem for pairwise coprime moduli')[0]['statement_id'],'NT-CRT')
        self.assertEqual(g.search('Stars and bars for positive solutions')[0]['statement_id'],'COMB-STARS-POS')
    def test_record_kinds(self):
        self.assertEqual(sum(self.byid[i]['record_kind']=='theorem' for i in self.report['batch4_record_ids']),14)
        self.assertEqual(sum(self.byid[i]['record_kind']=='algorithm' for i in self.report['batch4_record_ids']),2)
