import unittest
from mathgraph.scope_first import study,scoped_base
from mathgraph.expanded_run import DEV
from mathgraph.corpus_review import validate_batch5
from mathgraph.checker import load_jsonl,ValidationError

class ScopeFirstTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _,cls.rs,cls.g=validate_batch5();cls.q=load_jsonl(DEV,'query_id');cls.lookup={r['statement_id']:r for r in cls.rs};cls.result=study(cls.q,cls.rs,cls.g)
        cls.c={c['id']:c for c in cls.result['configurations']}
    def test_grid(self): self.assertEqual((self.result['run_count'],self.result['configuration_count']),(1344,112))
    def test_zero_matches_retained(self): self.assertEqual(len(scoped_base([],self.lookup,'sssp','bm25')),5)
    def test_task_restricted(self):
        for c in self.c.values():
            if c['variant'].startswith('scoped') or c['variant']=='task_lookup':
                for q,r in zip(self.q,c['runs']): self.assertTrue(all(self.lookup[s]['task']==q['task'] for s in r['candidate_ids']))
    def test_budget(self):
        for c in self.c.values():
            for r in c['runs']:
                self.assertLessEqual(len(r['candidate_ids']),c['budget']);self.assertLessEqual(len(r['returned_ids']),c['k']);self.assertLessEqual(set(r['recommended_ids']),set(r['returned_ids']))
    def test_reject_benchmark(self):
        with self.assertRaises(ValidationError): study([dict(self.q[0],query_id='B001')],self.rs,self.g)
    def test_ceiling(self): self.assertEqual(sum(len(r['provisional_supported_ids']) for r in self.result['full_scope_diagnostic']),14)
    def test_task_lookup(self):
        for m in ('bm25','tfidf'):
            c=self.c[f'{m}/task_lookup/B5/k5'];self.assertEqual(sum(len(r['recommended_ids']) for r in c['runs']),14)
    def test_no_recommendation_when_unknown(self): self.assertEqual(self.c['bm25/scoped_none/B5/k5']['runs'][1]['recommended_ids'],[])
    def test_live_mock(self):
        class Mock:
            digest='synthetic';version='test';calls=[]
            def embed(self,texts):return [[1.,float(i%3+1)] for i,_ in enumerate(texts)]
        self.assertEqual(study(self.q[:1],self.rs,self.g,Mock())['configuration_count'],168)
