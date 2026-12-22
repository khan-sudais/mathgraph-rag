import unittest
from mathgraph.expanded_dashboard import ExpandedDashboard, ASSETS
from mathgraph.checker import ValidationError
from mathgraph.scope_first import study

class ExpandedDashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.app=ExpandedDashboard()
    def request(self,i=0,**changes):
        q=self.app.queries[i]; b=dict(text=q['text'],task=q['task'],facts=q['facts'],method='bm25',budget=5,k=5); b.update(changes); return self.app.dispatch('/api/search',b)
    def test_catalog(self):
        c=self.app.catalog(); self.assertEqual((len(c['records']),len(c['edges']),len(c['sources']),len(c['queries'])),(100,162,73,12));self.assertTrue(all(q['query_id'].startswith('DEVX-') for q in c['queries']))
    def test_strong_baseline(self):
        d=self.request();self.assertEqual(set(d['variants']['task_lookup']['provisional_supported_ids']),{'SP-BFS','SP-DIJKSTRA','SP-BF'});self.assertEqual(d['variants']['global_none']['provisional_supported_ids'],[])
    def test_unknown(self):
        d=self.request(1);self.assertFalse(d['variants']['task_lookup']['provisional_supported_ids']);self.assertTrue(d['variants']['task_lookup']['returned_ids'])
    def test_no_false_recommendations(self):
        d=self.request(11);self.assertEqual(d['variants']['task_lookup']['provisional_supported_ids'],[])
    def test_conflict(self):
        with self.assertRaises(ValidationError):self.request(facts={'finite_directed_graph':True,'finite_undirected_graph':True})
    def test_bad_input(self):
        for b in ({'budget':True},{'k':10},{'task':'wrong'},{'facts':{'made_up':True}},{'text':''},{'method':'fake'},{'query_id':'test'}):
            with self.assertRaises(ValidationError):self.request(**b)
    def test_report(self):
        r=self.app.report();self.assertEqual(r['live']['run_count'],8064);self.assertEqual(r['scope_first']['run_count'],1344)
    def test_assets(self):
        for f in ('index.html','app.js','style.css'):self.assertGreater((ASSETS/f).stat().st_size,100)
    def test_scope_parity(self):
        result=study(self.app.queries,self.app.records,self.app.graph); configs={x['id']:x for x in result['configurations']}
        for i,q in enumerate(self.app.queries):
            for method in ('bm25','tfidf'):
                d=self.request(i,method=method)
                for name,v in d['variants'].items():
                    expected=configs[f'{method}/{name}/B5/k5']['runs'][i]
                    self.assertEqual(v['returned_ids'],expected['returned_ids']);self.assertEqual(v['provisional_supported_ids'],expected['recommended_ids'])
    def test_semantic_mock(self):
        class Mock:
            digest='synthetic'
            def embed(self,texts): return [[1.,float(i%3+1)] for i,_ in enumerate(texts)]
        q=self.app.queries[0]; a=ExpandedDashboard(embedder_factory=lambda timeout:Mock());d=a.dispatch('/api/search',dict(text=q['text'],task=q['task'],facts=q['facts'],method='semantic',budget=5,k=5));self.assertEqual(d['model']['dimension'],2);self.assertEqual(d['model']['digest'],'synthetic');self.assertEqual(len(d['variants']),6)
