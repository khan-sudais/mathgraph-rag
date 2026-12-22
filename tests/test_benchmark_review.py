import json
import shutil
import tempfile
import unittest
from pathlib import Path
from mathgraph.benchmark_review import inspect

class BenchmarkReviewTests(unittest.TestCase):
    def test_counts(self):
        r=inspect()
        self.assertEqual((r['queries'],r['pairs']), (50,25))
        self.assertEqual(r['review_coverage']['judgments_template.csv']['slots'],5000)
        self.assertEqual(r['review_coverage']['record_review.csv']['slots'],100)
        self.assertEqual(r['review_coverage']['edge_review.csv']['slots'],162)
    def test_blank(self):
        r=inspect()
        self.assertFalse(r['ranking_executed'])
        self.assertTrue(all(v['rows_with_required_fields']==0 for v in r['review_coverage'].values()))
    def test_fingerprint(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)/'draft'; shutil.copytree('archive/benchmark_draft',folder)
            with (folder/'queries.jsonl').open('a',encoding='utf8') as f: f.write('\n')
            with self.assertRaisesRegex(ValueError,'query fingerprint'): inspect(folder)
    def test_missing_judgment(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)/'draft'; shutil.copytree('archive/benchmark_draft',folder)
            path=folder/'judgments_template.csv'
            path.write_text('\n'.join(path.read_text(encoding='utf-8-sig').splitlines()[:-1])+'\n',encoding='utf-8-sig')
            with self.assertRaisesRegex(ValueError,'missing or duplicate'): inspect(folder)
    def test_domain_balance(self):
        self.assertEqual(inspect()['domains'],{'graph_algorithms':12,'graph_theorems':8,'combinatorics':6,'number_theory':8,'linear_algebra':8,'probability':8})
