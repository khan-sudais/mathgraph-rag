import copy
import unittest
from mathgraph.evaluation_score import evaluate


def fixture():
    q=[{'query_id':'A','domain':'fixture','pair_id':'P'}, {'query_id':'B','domain':'fixture','pair_id':'P'}]
    s=[{'statement_id':i} for i in ('x','y','z')]
    j=[dict(query_id=a,statement_id=b,relevance=r,applicability=v,reviewer='synthetic',evidence_locator='fixture',rationale='fixture') for a,b,r,v in [('A','x','direct','applicable'),('A','y','supporting','applicable'),('A','z','irrelevant','not_applicable'),('B','x','direct','contradicted'),('B','y','direct','conditional'),('B','z','irrelevant','not_applicable')]]
    def config(id,a,b): return {'id':id,'mode':'checked','k':2,'budget':3,'runs':[{'query_id':'A','returned_ids':a,'recommended_ids':[i for i in a if i=='x']},{'query_id':'B','returned_ids':b,'recommended_ids':[]}]}
    return q,s,j,[config('baseline',['y'],['y']),config('graph',['x','y'],['y'])]

class ScoreTests(unittest.TestCase):
    def test_metrics(self):
        r=evaluate(*fixture()); a=r['configurations']['graph']['aggregate']; m=a['means']; self.assertEqual(m['applicable_recall_at_k'],1); self.assertEqual(a['denominators']['applicable_recall_at_k'],1); self.assertEqual(m['applicable_precision_at_k'],.25); self.assertEqual(m['no_applicable_abstention'],1); self.assertEqual(m['supporting_at_k'],.25); self.assertEqual(m['unfilled_at_k'],.25)
    def test_comparison(self):
        c=evaluate(*fixture())['matched_comparisons'][0]; self.assertEqual((c['improved'],c['eligible_queries'],c['mean_query_delta']), (1,1,1)); self.assertEqual(c['pair_mean_deltas'],{'P':1})
    def test_incomplete(self):
        q,s,j,c=fixture(); self.assertRaisesRegex(ValueError,'exhaustive',evaluate,q,s,j[:-1],c)
    def test_duplicate(self):
        q,s,j,c=fixture(); self.assertRaisesRegex(ValueError,'duplicate judgment',evaluate,q,s,j+[j[0]],c)
    def test_uncertain(self):
        q,s,j,c=fixture(); j[0]['relevance']='uncertain'; self.assertRaisesRegex(ValueError,'unresolved',evaluate,q,s,j,c)
    def test_provenance(self):
        q,s,j,c=fixture(); j[0]['reviewer']=''; self.assertRaisesRegex(ValueError,'provenance',evaluate,q,s,j,c)
    def test_irrelevant(self):
        q,s,j,c=fixture(); j[2]['applicability']='applicable'; self.assertRaisesRegex(ValueError,'irrelevant',evaluate,q,s,j,c)
    def test_bad_rank(self):
        q,s,j,c=fixture(); c[0]['runs'][0]['returned_ids']=['x','x']; self.assertRaisesRegex(ValueError,'returned IDs',evaluate,q,s,j,c)
    def test_bad_recommendation(self):
        q,s,j,c=fixture(); c[0]['runs'][0]['recommended_ids']=['x']; self.assertRaisesRegex(ValueError,'recommended IDs',evaluate,q,s,j,c)
    def test_raw(self):
        q,s,j,c=fixture(); c[0]['mode']='raw'; self.assertRaisesRegex(ValueError,'raw rankings',evaluate,q,s,j,c); [r.update(recommended_ids=None) for r in c[0]['runs']]; a=evaluate(q,s,j,c)['configurations']['baseline']['aggregate']; self.assertIsNone(a['means']['no_applicable_abstention'])
    def test_no_eligible(self):
        q,s,j,c=fixture(); j[0]['applicability']='conditional'; r=evaluate(q,s,j,c); self.assertIsNone(r['configurations']['graph']['aggregate']['means']['applicable_recall_at_k']); self.assertIsNone(r['matched_comparisons'][0]['mean_query_delta'])
    def test_unsupported_recommendation(self):
        q,s,j,c=fixture(); c[1]['runs'][1]['recommended_ids']=['y']; a=evaluate(q,s,j,c)['configurations']['graph']['aggregate']; self.assertEqual(a['means']['unsupported_recommendation_count'],.5); self.assertEqual(a['means']['no_applicable_abstention'],0)
    def test_coverage(self):
        q,s,j,c=fixture(); c[0]['runs'].pop(); self.assertRaisesRegex(ValueError,'coverage',evaluate,q,s,j,c)
