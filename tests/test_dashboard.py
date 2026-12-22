import unittest
from pathlib import Path
from mathgraph.dashboard import Dashboard, ASSETS
from mathgraph.checker import ValidationError
class DashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.app=Dashboard(Path('archive/data'),Path('archive/results/windows-v0.8.2-summary-excerpt.json'))
    def test_catalog(self):
        d=self.app.catalog(); self.assertEqual((len(d['records']),len(d['edges']),len(d['queries'])),(20,31,24))
    def test_q04(self):
        d=self.app.dispatch('/api/search',{'text':self.app.queries[3]['text']}); self.assertEqual(d['retrieval']['recommendation_ids'],['SP-DAG','SP-BF']); self.assertEqual(d['model']['status'],'disabled')
    def test_unknown(self): self.assertEqual(self.app.dispatch('/api/search',{'text':self.app.queries[21]['text']})['answer']['outcome'],'clarify_conditions')
    def test_invalid(self):
        for body in ({},{'text':'x','model':'yes'},{'text':'x','task':'mst'},{'text':'x'*4001}):
            with self.assertRaises(ValidationError): self.app.dispatch('/api/search',body)
    def test_report(self): self.assertEqual(len(self.app.report()['summary']),12)
    def test_assets(self):
        for f in ('index.html','app.js','style.css'): self.assertTrue((ASSETS/f).is_file())
    def test_conflict(self): self.assertEqual(self.app.dispatch('/api/search',{'text':'Find single-source shortest distances. Negative edge. All edge weights are nonnegative. DAG.'})['answer']['outcome'],'clarify_conflict')
