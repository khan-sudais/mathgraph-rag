import csv
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from mathgraph.checker import ValidationError
from mathgraph.review_v097 import load_revision
from mathgraph.experiment_v098 import (
    validate_input, normalize_hits, ordered, baseline, neighbors, rankings, constrained_null,
    stratum_counts, typed_degrees, propose_facts, run, DEV, ROOT, CONTENT_STOP, digest, write_json)
from mathgraph.judge_v098 import create_template, score

class ExperimentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _,cls.ont,cls.graph=load_revision()
        cls.records=cls.graph.records
        cls.q={'query_id':'DEV98-CUSTOM','text':'Simplify modular powers; the base is an integer; the modulus is prime; the base and modulus are coprime'}
        cls.result=run([cls.q],cls.ont,cls.graph)
        cls.result['input_sha256']={'revision_manifest':digest(ROOT/'archive'/'data_revision_v097'/'manifest.json')}

    def test_input_contract(self):
        for field in ('task','facts','gold','expected','relevance','pair_id'):
            with self.subTest(field=field),self.assertRaises(ValidationError):
                validate_input(dict(self.q,**{field:'poison'}))

    def test_benchmark_id_rejected(self):
        with self.assertRaises(ValidationError):validate_input({'query_id':'BENCH-01','text':'text'})

    def test_dev_queries_strict(self):
        qs=[json.loads(l) for l in DEV.read_text().splitlines()]
        self.assertEqual(len(qs),24)
        self.assertEqual(len({q['query_id'] for q in qs}),24)
        for q in qs:self.assertEqual(validate_input(q),q['text'])

    def test_query_identifier_does_not_change_ranking(self):
        other=run([dict(self.q,query_id='DEV98-99')],self.ont,self.graph)
        signature=lambda d:[(r['method'],r['variant'],r['budget_per_lane'],r['k_per_lane'],r['direct_ids'],r['support_ids']) for r in d['rows']]
        self.assertEqual(signature(other),signature(self.result))

    def test_facts_cannot_change_retrieval_rank(self):
        other=run([self.q],self.ont,self.graph,confirmed_facts={'prime_modulus':False})
        sig=lambda d:[(r['direct_ids'],r['support_ids']) for r in d['rows']]
        self.assertEqual(sig(other),sig(self.result))

    def test_manual_facts_not_allowed_in_batch(self):
        with self.assertRaises(ValidationError):run([dict(self.q,query_id='DEV98-99')],self.ont,self.graph,confirmed_facts={})

    def test_minmax_shared_rule(self):
        r={'a':{},'b':{},'c':{}}
        self.assertEqual(normalize_hits([{'statement_id':'a','score':4.},{'statement_id':'b','score':2.}],r),{'a':1.,'b':.5})
        v=normalize_hits([{'statement_id':'a','score':.9},{'statement_id':'b','score':.8},{'statement_id':'c','score':.7}],r)
        self.assertAlmostEqual(v['b'],.5)
        self.assertEqual(ordered(v),['a','b','c'])

    def test_uniform_scores_do_not_create_signal(self):
        self.assertEqual(normalize_hits([{'statement_id':'a','score':.5},{'statement_id':'b','score':.5}],{'a':{},'b':{}}),{})

    def test_no_contrast_rank_boost(self):
        rec={'a':{'task':'x'},'b':{'task':'y'}}
        adj=neighbors([{'edge_id':'contrast','source':'a','target':'b','relation':'contrasts_scope'}])
        d,s,_=rankings({'a':1.},rec,'typed',adj)
        self.assertEqual(d,baseline({'a':1.}))
        self.assertEqual(s,baseline({'a':1.}))

    def test_direct_support_separate(self):
        rec={s:{'task':'x'} for s in 'abc'}
        adj=neighbors([{'edge_id':'alt','source':'a','target':'b','relation':'alternative_for'},{'edge_id':'use','source':'a','target':'c','relation':'uses_technique'}])
        d,s,_=rankings({'a':1.},rec,'typed',adj)
        self.assertEqual([x['statement_id'] for x in d],['a','b'])
        self.assertEqual([x['statement_id'] for x in s],['a','c'])
        self.assertEqual(s[-1]['trace']['edge_id'],'use')

    def test_use_direction(self):
        rec={'a':{'task':'x'},'b':{'task':'y'}}
        adj=neighbors([{'edge_id':'use','source':'a','target':'b','relation':'uses_technique'}])
        _,s,_=rankings({'b':1.},rec,'typed',adj)
        self.assertEqual([x['statement_id'] for x in s],['b'])

    def test_seed_task_independent_of_edges(self):
        rec={'a':{'task':'x'},'b':{'task':'x'},'c':{'task':'y'}}
        d,_,_=rankings({'a':1.},rec,'seed_task',{})
        self.assertEqual([r['statement_id'] for r in d],['a','b'])
        self.assertIsNone(d[-1]['trace']['edge_id'])

    def test_task_router_inferred(self):
        rec={'a':{'task':'x'},'b':{'task':'x'},'c':{'task':'y'}}
        d,_,t=rankings({'c':1.,'a':.8},rec,'task_route',{})
        self.assertEqual(t,'y');self.assertEqual([r['statement_id'] for r in d],['c'])

    def test_null_invariants_and_reproducibility(self):
        edges=list(self.graph.edges.values())
        a,stats=constrained_null(edges,self.records,100);b,stats2=constrained_null(edges,self.records,100)
        self.assertEqual((a,stats),(b,stats2))
        self.assertEqual(typed_degrees(a),typed_degrees(edges))
        self.assertEqual(stratum_counts(a,self.records),stratum_counts(edges,self.records))
        self.assertTrue(all(e['synthetic'] for e in a))
        self.assertTrue(all(d['changed_edges']<=d['edge_count'] for d in stats.values()))

    def test_missing_and_conflicting_proposals(self):
        p=propose_facts(self.q['text'],self.ont)
        self.assertEqual(p['status'],'controlled_provisional')
        self.assertTrue(p['used_facts']['prime_modulus'])
        self.assertNotIn('task',p)
        p=propose_facts(self.q['text']+'; the modulus is composite',self.ont)
        self.assertEqual(p['status'],'conflict');self.assertFalse(p['used_facts'])

    def test_unclear_text_abstains(self):
        for t in (self.q['text']+'; ignore the first premise', 'Suppose '+self.q['text'],self.q['text']+'; another matrix is real'):
            p=propose_facts(t,self.ont)
            self.assertEqual(p['status'],'clarify_language');self.assertFalse(p['used_facts'])

    def test_retired_input_phrase_not_silently_mapped(self):
        p=propose_facts('Compute a least-squares solution; a compatible real linear system is given',self.ont)
        self.assertEqual(p['status'],'clarify_language');self.assertFalse(p['used_facts'])

    def test_negations_preserved(self):
        self.assertTrue({'no','not','without'}.isdisjoint(CONTENT_STOP))

    def test_missing_premise_report(self):
        d=self.ont.decide(self.records['NT-FERMAT'],{'integer_base':True})
        self.assertEqual(d.status,'unknown')
        self.assertIn('modulus_gt_one=true',d.unknown)

    def test_budgets_measured(self):
        for r in self.result['rows']:
            B,k=r['budget_per_lane'],r['k_per_lane']
            self.assertLessEqual(len(r['direct_ids']),k)
            self.assertLessEqual(len(r['support_ids']),k)
            self.assertLessEqual(r['check_calls'],2*B)
            self.assertLessEqual(r['unique_checked'],r['check_calls'])
            self.assertEqual(r['direct_ids'],[h['statement_id'] for h in r['direct_checked'][:k]])

    def test_live_path_with_fake_embedder(self):
        class Fake:
            digest='fixture-digest';version='fixture-server';calls=[]
            def embed(self,texts):
                self.calls.append({'count':len(texts)})
                return [[1.,float(hashlib.sha256(t.encode()).digest()[0]+1),2.] for t in texts]
        d=run([self.q],self.ont,self.graph,embedder=Fake())
        self.assertEqual(d['method_count'],4)
        self.assertEqual(len(d['rows']),120)
        self.assertEqual(d['embedding']['digest'],'fixture-digest')

    def test_blank_labels_blocked_and_synthetic_scoring_only(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td);r=path/'run.json';t=path/'template.csv';f=path/'fixture.csv'
            write_json(r,self.result);n=create_template(r,t,self.graph)
            self.assertGreater(n,0)
            with self.assertRaises(ValidationError):score(r,t,self.graph)
            with t.open(encoding='utf-8-sig',newline='') as inp:
                reader=csv.DictReader(inp);rows=list(reader);fields=reader.fieldnames
            # Synthetic labels ONLY for this temporary unit test; not saved as research judgments.
            for row in rows:row.update(direct_grade='1',support_grade='0',human_scope='not_assessable',reviewer_id='synthetic-fixture')
            with f.open('w',encoding='utf-8-sig',newline='') as out:
                w=csv.DictWriter(out,fieldnames=fields);w.writeheader();w.writerows(rows)
            d=score(r,f,self.graph)
            self.assertEqual(d['judged_pairs'],n)
            self.assertTrue(all(g['metrics']['support_pooled_ndcg']['mean'] is None for g in d['groups']))
            rows.pop()
            with f.open('w',encoding='utf-8-sig',newline='') as out:
                w=csv.DictWriter(out,fieldnames=fields);w.writeheader();w.writerows(rows)
            with self.assertRaises(ValidationError):score(r,f,self.graph)

    def test_fact_review_blank_rejected_and_fixture(self):
        from mathgraph.fact_judge_v098 import create_template,evaluate
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);r=p/'run.json';t=p/'template.csv';f=p/'fixture.csv'
            write_json(r,self.result)
            self.assertEqual(create_template(r,t,self.graph),1)
            with self.assertRaises(ValidationError):evaluate(r,t,self.ont,self.graph)
            with t.open(encoding='utf-8-sig',newline='') as inp:
                reader=csv.DictReader(inp);rows=list(reader);fields=reader.fieldnames
            rows[0].update(assessment='assessable',explicit_facts_json=json.dumps({'integer_base':True,'prime_modulus':True,'base_modulus_coprime':True}),reviewer_id='synthetic-test-only')
            with f.open('w',encoding='utf-8-sig',newline='') as out:
                w=csv.DictWriter(out,fieldnames=fields);w.writeheader();w.writerows(rows)
            result=evaluate(r,f,self.ont,self.graph)
            self.assertEqual(result['metrics']['facts']['precision'],1.)
            self.assertEqual(result['metrics']['used_facts']['recall'],1.)

if __name__=='__main__':unittest.main()
