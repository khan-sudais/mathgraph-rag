import csv
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from mathgraph import experiment_v098 as old, experiment_v099 as new
from mathgraph import review_v097, review_v099
from mathgraph.evaluate_v099 import provenance_check, lane_metrics, template, score_pairs, score_facts
from mathgraph.checker import ValidationError

class V099Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m,cls.o,cls.g=review_v099.load_revision()
        cls.q={'query_id':'DEV98-CUSTOM','text':'Count unordered selections; n and k are integers with 0 < k < n'}
        cls.result=new.run([cls.q],cls.o,cls.g)
        cls.result['input_sha256']={'revision_manifest':new.digest(review_v099.DATA/'manifest.json'),'queries':None,'runner':new.digest(new.__file__)}
    def test_parent_unchanged(self):
        m,o,g=review_v097.load_revision()
        self.assertEqual(len(g.records),100)
        self.assertEqual(len(g.edges),153)
        self.assertEqual(len(o.predicates),56)
        self.assertEqual(self.g.edges,g.edges)
        self.assertEqual(new.DEV.read_bytes(),old.DEV.read_bytes())
    def test_counts(self):
        self.assertEqual(self.m['counts'],{'records':100,'edges':153,'sources':74})
        self.assertEqual(len(self.o.predicates),61)
        self.assertEqual(len(self.o.rules),29)
    def test_missing_selection_role(self):
        d=self.o.decide(self.g.records['COMB-CHOOSE'],{'interior_n_k_selection':True})
        self.assertEqual(d.status,'unknown')
        self.assertIn('selection_n_k_roles=true',d.unknown)
    def test_explicit_selection_role(self):
        p=new.propose_facts(self.q['text']+'; n is the number of distinct objects and k is the number selected without replacement',self.o)
        self.assertEqual(p['status'],'controlled_provisional')
        self.assertEqual(self.o.decide(self.g.records['COMB-CHOOSE'],p['used_facts']).status,'supported')
        self.assertNotIn('composition_n_k_roles',p['used_facts'])
        self.assertEqual(self.o.decide(self.g.records['COMB-STARS-POS'],p['used_facts']).status,'unknown')
    def test_composition_range_guard(self):
        f={'positive_sum_parameters':True,'composition_n_k_roles':True}
        self.assertEqual(self.o.decide(self.g.records['COMB-STARS-POS'],f).status,'unknown')
        f['positive_parts_unrestricted']=True
        self.assertEqual(self.o.decide(self.g.records['COMB-STARS-POS'],f).status,'supported')
        self.assertEqual(self.o.decide(self.g.records['COMB-STARS-NONNEG'],f).status,'unknown')
    def test_moment_common_space(self):
        f={'finite_second_moment_rv_family':True}
        closed,_=self.o.closure(f)
        self.assertTrue(closed['finite_integrable_rv_family'])
        self.assertNotIn('common_probability_space_rv_family',closed)
        self.assertEqual(self.o.decide(self.g.records['PR-LINEAR'],f).status,'unknown')
        self.assertEqual(self.o.decide(self.g.records['PR-LINEAR'],dict(f,common_probability_space_rv_family=True)).status,'supported')
        self.assertEqual(self.o.decide(self.g.records['PR-VAR-IND'],dict(f,mutually_independent_rv_family=True)).status,'supported')
    def test_independence_false_not_common_space(self):
        f,_=self.o.closure({'mutually_independent_rv_family':False})
        self.assertNotIn('common_probability_space_rv_family',f)
    def test_forest_rules(self):
        f,_=self.o.closure({'undirected_acyclic':True})
        for k in ['bipartite_graph','planar_graph','finite_undirected_graph']: self.assertTrue(f[k])
    def test_connected_empty_conflict(self):
        with self.assertRaises(ValidationError):self.o.closure({'is_connected':True,'nonempty_graph':False})
    def test_ambiguous_connected_not_extracted(self):
        p=new.propose_facts('Find an edge upper bound; the graph is a finite directed graph; the graph is connected',self.o)
        self.assertEqual(p['status'],'clarify_language');self.assertFalse(p['used_facts'])
    def test_scope_notes_and_source_fixes(self):
        for k,r in self.g.records.items():
            self.assertNotIn('original benchmark unchanged',r.get('scope_limit',''))
        self.assertIn('UW-KONIG',self.g.records['TH-KONIG']['source_ids'])
    def test_scope_facts_never_change_rank(self):
        other=new.run([self.q],self.o,self.g,confirmed_facts={'selection_n_k_roles':True,'valid_n_k_selection':True})
        sig=lambda d:[(r['direct_ids'],r['support_ids']) for r in d['rows']]
        self.assertEqual(sig(self.result),sig(other))
    def test_live_transport_fixture(self):
        class Fake:
            digest='synthetic-digest';version='fixture';calls=[]
            def embed(self,texts):
                self.calls.append({'count':len(texts)})
                return [[1.,float(hashlib.sha256(t.encode()).digest()[0]+1),2.] for t in texts]
        x=new.run([self.q],self.o,self.g,embedder=Fake())
        self.assertEqual(len(x['rows']),120)
    def test_provenance_guard(self):
        self.assertIn('not_ground_truth',provenance_check(['PRELIM-A-NOT-HUMAN'],'preliminary'))
        for ids,kind,attest in [(['PRELIM-A'],'human_declared',True),(['human-01'],'human_declared',False),(['human-01'],'preliminary',False)]:
            with self.assertRaises(ValidationError):provenance_check(ids,kind,attest)
    def test_scope_qualified_distinction(self):
        gold=[(2,0,'contradicted'),(2,0,'met')]
        x=lane_metrics(gold,gold[:1],1,0)
        self.assertEqual(x['topic_pooled_ndcg'],1.)
        self.assertEqual(x['scope_qualified_pooled_ndcg'],0.)
        self.assertEqual(x['relevant_contradicted_at_k'],1.)
        self.assertIsNone(lane_metrics(gold[:1],gold[:1],1,0)['scope_qualified_pooled_ndcg'])
    def test_templates_and_scoring(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);r=p/'run.json';j=p/'j.csv';f=p/'f.csv';filled=p/'filled.csv';ff=p/'filled-facts.csv'
            new.write_json(r,self.result)
            n=template(r,j);self.assertGreater(n,0);self.assertEqual(template(r,f,'fact'),1)
            with self.assertRaises(ValidationError):score_pairs(r,j,'preliminary')
            with self.assertRaises(ValidationError):score_facts(r,f,'preliminary')
            for src,dest,fact in [(j,filled,False),(f,ff,True)]:
                with src.open(encoding='utf-8-sig',newline='') as inp:
                    rd=csv.DictReader(inp);rows=list(rd);fields=rd.fieldnames
                for x in rows:
                    x['reviewer_id']='PRELIM-synthetic-fixture'
                    if fact:x.update(assessment='assessable',explicit_facts_json='{}')
                    else:x.update(direct_grade='2',support_grade='0',human_scope='missing')
                with dest.open('w',encoding='utf-8-sig',newline='') as out:
                    w=csv.DictWriter(out,fieldnames=fields);w.writeheader();w.writerows(rows)
            result=score_pairs(r,filled,'preliminary')
            self.assertEqual(result['judged_pairs'],n)
            self.assertTrue(all(g['metrics']['direct_scope_qualified_pooled_ndcg']['mean'] is None for g in result['groups']))
            with self.assertRaises(ValidationError):score_pairs(r,filled,'human_declared',True)
            self.assertEqual(score_facts(r,ff,'preliminary')['assessable_queries'],1)
if __name__=='__main__':unittest.main()
