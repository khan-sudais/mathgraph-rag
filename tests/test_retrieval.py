import unittest
from pathlib import Path
from mathgraph.checker import load_corpus, load_jsonl, ValidationError
from mathgraph.retrieval import LexicalIndex, tokenize, document_text
from mathgraph.search import diagnostics, evaluate

DATA=Path(__file__).resolve().parents[1]/'archive' / 'data'
class RetrievalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records=load_corpus(DATA)
        cls.index=LexicalIndex(cls.records)
    def test_normalization(self):
        self.assertEqual(tokenize('Borůvka—BFS'),['boruvka','bfs'])
    def test_empty(self):
        for m in ('bm25','tfidf'): self.assertEqual(self.index.search('  ',m),[])
    def test_unseen(self):
        for m in ('bm25','tfidf'): self.assertEqual(self.index.search('zzxxyy',m),[])
    def test_exact_name(self):
        for m in ('bm25','tfidf'): self.assertEqual(self.index.search('Kruskal',m)[0]['statement_id'],'MST-KRUSKAL')
    def test_k_limit(self):
        for m in ('bm25','tfidf'): self.assertEqual(len(self.index.search('graph',m,2)),2)
    def test_invalid_k(self):
        for k in (0,-1,True,1.5):
            with self.assertRaises(ValidationError): self.index.search('graph',k=k)
    def test_unknown_method(self):
        with self.assertRaises(ValidationError): self.index.search('graph','other')
    def test_no_label_leakage(self):
        altered=[dict(s,task='secretlabel',required_all=[],review_status='secretlabel') for s in self.records]
        for m in ('bm25','tfidf'):
            self.assertEqual(self.index.search('shortest paths',m),LexicalIndex(altered).search('shortest paths',m))
            self.assertEqual(LexicalIndex(altered).search('secretlabel',m),[])
    def test_tie_break(self):
        r=dict(self.records[0]); other=dict(r,statement_id='ZZ'); r['statement_id']='AA'
        for m in ('bm25','tfidf'): self.assertEqual([h['statement_id'] for h in LexicalIndex([other,r]).search('breadth',m)],['AA','ZZ'])
    def test_permutation_invariance(self):
        for m in ('bm25','tfidf'): self.assertEqual(self.index.search('graph',m),LexicalIndex(self.records[::-1]).search('graph',m))
    def test_proxy_metrics(self):
        result=diagnostics([{'statement_id':'A'},{'statement_id':'B'}],{'B','C'},5)
        self.assertEqual(result['precision_at_k'],.2); self.assertEqual(result['recall_at_k'],.5); self.assertEqual(result['reciprocal_rank_at_k'],.5)
    def test_batch(self):
        qs=load_jsonl(DATA/'retrieval_queries.jsonl','query_id')
        gold={q['query_id']:q for q in load_jsonl(DATA/'queries.jsonl','query_id')}
        out=evaluate(self.index,self.records,qs,gold,5)
        self.assertEqual(len(out['runs']),48)
        self.assertEqual(set(out['summary']),{'bm25','tfidf'})
        self.assertTrue(all(0<=r['diagnostics']['precision_at_k']<=1 for r in out['runs']))
    def test_text_fields(self):
        self.assertEqual(document_text({'title':'a','statement':'b','conclusion':'c','task':'d'}),'a b c')
