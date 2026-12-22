import unittest,json
from pathlib import Path
from mathgraph.expanded_run import run, select, validate_queries, DEV
from mathgraph.corpus_review import validate_batch5
from mathgraph.checker import load_jsonl, ValidationError
from mathgraph.budget_study import typed_degrees

class ExpandedRunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _,cls.records,cls.graph=validate_batch5()
        cls.lookup={r['statement_id']:r for r in cls.records}
        cls.queries=load_jsonl(DEV,'query_id')
        cls.result=run(cls.queries,cls.records,cls.graph)
    def test_grid(self):
        self.assertEqual(self.result['run_count'],5376)
        self.assertEqual(self.result['configuration_count'],448)
    def test_no_benchmark(self):
        self.assertTrue(all(q['query_id'].startswith('DEVX-') for q in self.queries))
        with self.assertRaises(ValidationError): validate_queries([dict(self.queries[0],query_id='B001')],self.records)
    def test_no_labels(self):
        with self.assertRaises(ValidationError): validate_queries([dict(self.queries[0],gold=['SP-BFS'])],self.records)
    def test_invalid_task(self):
        with self.assertRaises(ValidationError): validate_queries([dict(self.queries[0],task='unrecognized')],self.records)
    def test_scope(self):
        _,hits,recs=select(self.lookup,[{'statement_id':'NT-EULER'},{'statement_id':'NT-FERMAT'},{'statement_id':'LA-RANK'}], 'modular_exponent_identity',self.queries[7]['facts'],3,3)
        self.assertEqual(hits,['NT-EULER']); self.assertEqual(recs,hits)
    def test_unknown(self):
        _,hits,recs=select(self.lookup,[{'statement_id':'SP-BF'}],'sssp',{},1,1)
        self.assertEqual(hits,['SP-BF']); self.assertEqual(recs,[])
    def test_budget(self):
        _,hits,_=select(self.lookup,[{'statement_id':'LA-RANK'},{'statement_id':'NT-EULER'}],'modular_exponent_identity',self.queries[6]['facts'],1,1)
        self.assertEqual(hits,[])
    def test_controls(self):
        for es in self.result['synthetic_edges'].values(): self.assertEqual(typed_degrees(es),typed_degrees(self.graph.edges.values()))
    def test_recommendations_subset(self):
        for c in self.result['configurations']:
            for r in c['runs']:
                self.assertLessEqual(len(r['returned_ids']),c['k'])
                if c['mode']=='raw': self.assertIsNone(r['recommended_ids'])
                else: self.assertLessEqual(set(r['recommended_ids']),set(r['returned_ids']))
    def test_mock_semantic(self):
        class Mock:
            digest='synthetic'; version='test'; calls=[]
            def embed(self,texts): return [[1.,float(i%3+1)] for i,_ in enumerate(texts)]
        r=run(self.queries[:1],self.records,self.graph,Mock())
        self.assertEqual(r['run_count'],672); self.assertEqual(r['embedding']['dimension'],2)
