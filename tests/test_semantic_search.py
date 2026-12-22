import unittest
from pathlib import Path
from mathgraph.checker import load_corpus,load_jsonl,ValidationError
from mathgraph.graph import load_graph
from mathgraph.semantic_search import *

class Fixture:
    # Artificial vectors for plumbing only, NOT semantic measurements.
    def embed(self,texts): return [[1.,float(i%3),.5] for i,_ in enumerate(texts)]

class SemanticTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=Path('archive/data'); cls.records=load_corpus(cls.data); cls.graph=load_graph(cls.data,cls.records)
        cls.index=SemanticIndex(cls.records,cls.graph,Fixture())
    def test_count(self): self.assertEqual(len(self.index.vectors),20)
    def test_norm(self): self.assertAlmostEqual(math.hypot(*normalize([3,4])),1)
    def test_invalid_vectors(self):
        for v in ([0,0],[True,1],[float('nan')],[float('inf')],[],['1']):
            with self.assertRaises(ValidationError): normalize(v)
    def test_dimension(self):
        with self.assertRaises(ValidationError): validate_vectors([[1,2],[1]],2)
    def test_count_mismatch(self):
        with self.assertRaises(ValidationError): validate_vectors([[1]],2)
    def test_query_instruction(self): self.assertTrue(query_text('hello').endswith('\nQuery: hello'))
    def test_blank(self):
        with self.assertRaises(ValidationError): query_text(' ')
    def test_rank(self):
        hits=self.index.semantic(self.index.vectors[0]); self.assertAlmostEqual(hits[0]['cosine'],1)
        self.assertEqual(len(hits),20)
    def test_graph(self):
        hits=self.index.semantic(self.index.vectors[0],True)
        self.assertTrue(any(h['expansion_trace'] for h in hits))
    def test_candidate_budget(self): self.assertEqual(len(self.index.rank('x',self.index.vectors[0],'semantic',True,10)),10)
    def test_no_task_in_documents(self):
        modified=[dict(r,task='irrelevant label') for r in self.records]
        self.assertEqual(self.index.texts,SemanticIndex(modified,self.graph,Fixture()).texts)
    def test_transport(self):
        def t(path,payload,timeout):
            if path=='/api/tags': return {'models':[{'name':MODEL,'digest':'fixture'}]}
            if path=='/api/version': return {'version':'fixture'}
            self.assertEqual(path,'/api/embed'); self.assertIs(payload['truncate'],False); self.assertEqual(payload['model'],MODEL)
            return {'model':MODEL,'embeddings':[[1,0] for _ in payload['input']]}
        e=OllamaEmbedder(120,t); self.assertEqual(e.embed(['a','b']),[[1,0],[1,0]]); self.assertEqual(e.calls[0]['count'],2)
    def test_missing_model(self):
        with self.assertRaises(ValidationError): OllamaEmbedder(120,lambda *a:{'models':[]})
    def test_wrong_model(self):
        def t(path,*a):
            return {'models':[{'name':MODEL,'digest':'fixture'}]} if path=='/api/tags' else {'version':'fixture'} if path=='/api/version' else {'model':'other','embeddings':[[1]]}
        with self.assertRaises(ValidationError): OllamaEmbedder(120,t).embed(['a'])
    def test_batch(self):
        q=load_jsonl(self.data/'retrieval_queries.jsonl','query_id'); facts={x['query_id']:x['facts'] for x in load_jsonl(self.data/'query_facts.jsonl','query_id')}; gold={x['query_id']:x for x in load_jsonl(self.data/'queries.jsonl','query_id')}
        r=evaluate(self.index,q,facts,gold); self.assertEqual(r['run_count'],288); self.assertEqual(len(r['summary']),12)
        self.assertTrue(all(len(x['hits'])<=5 and x['candidate_count']<=10 for x in r['runs']))
        self.assertTrue(all(h['condition_check']['status']!='guarantee_not_met' for x in r['runs'] if '+scope+conditions' in x['method'] for h in x['hits']))
