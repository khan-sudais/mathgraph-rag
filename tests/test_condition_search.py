import unittest
import json
from pathlib import Path
from mathgraph.checker import load_corpus, load_jsonl, ValidationError
from mathgraph.graph import load_graph
from mathgraph.condition_search import ConditionIndex, evaluate, applicability_diagnostics, CONFIGS

DATA=Path(__file__).resolve().parents[1]/'archive' / 'data'

class ConditionSearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records=load_corpus(DATA)
        cls.index=ConditionIndex(cls.records,load_graph(DATA,cls.records))
        cls.queries=load_jsonl(DATA/'retrieval_queries.jsonl','query_id')
        cls.facts={q['query_id']:q['facts'] for q in load_jsonl(DATA/'query_facts.jsonl','query_id')}
        cls.gold={q['query_id']:q for q in load_jsonl(DATA/'queries.jsonl','query_id')}
    def run_query(self,qid,**kw):
        return self.index.search(next(q['text'] for q in self.queries if q['query_id']==qid),self.facts[qid],**kw)
    def test_facts_separate(self):
        self.assertEqual(self.facts,{qid:q['facts'] for qid,q in self.gold.items()})
        self.assertTrue(all(set(x)=={'query_id','facts'} for x in load_jsonl(DATA/'query_facts.jsonl','query_id')))
    def test_q04(self):
        hits=self.run_query('Q04',graph=True)['hits']
        self.assertEqual([h['statement_id'] for h in hits[:2]],['SP-DAG','SP-BF'])
        self.assertTrue(all(h['condition_check']['status']=='supported' for h in hits[:2]))
    def test_status_priority(self):
        order={'supported':0,'unknown':1,'guarantee_not_met':2}
        for q in self.queries:
            out=self.run_query(q['query_id'],graph=True,k=20)
            keys=[(order[h['condition_check']['status']],h['base_rank']) for h in out['hits']]
            self.assertEqual(keys,sorted(keys))
    def test_baseline_preserved(self):
        for q in self.queries:
            for method in ('bm25','tfidf'):
                for graph in (False,True):
                    expected=(self.index.index if graph else self.index.index.lexical).search(q['text'],method,5)
                    hits=self.run_query(q['query_id'],method=method,graph=graph,conditioned=False)['hits']
                    self.assertEqual([{k:h[k] for k in e} for h,e in zip(hits,expected)],expected)
                    self.assertEqual(len(hits),len(expected))
    def test_candidate_pool_preserved(self):
        for g in (False,True):
            a=self.run_query('Q04',graph=g,k=20,conditioned=False)
            b=self.run_query('Q04',graph=g,k=20)
            self.assertEqual({h['statement_id'] for h in a['hits']},{h['statement_id'] for h in b['hits']})
    def test_missing_facts_no_change(self):
        a=self.index.search('Kruskal',{},graph=True,conditioned=False)
        b=self.index.search('Kruskal',{},graph=True)
        self.assertEqual(a['hits'],b['hits'])
        self.assertTrue(all(h['condition_check']['status']=='unknown' for h in b['hits']))
    def test_no_lexical_seeds(self):
        self.assertEqual(self.index.search('zzzzzyyyyy',{},graph=True)['hits'],[])
    def test_invalid_facts(self):
        with self.assertRaises(ValidationError): self.index.search('Dijkstra',{'is_dag':True,'no_negative_cycle':False})
    def test_bad_k(self):
        for k in (0,-1,True,1.5):
            with self.assertRaises(ValidationError): self.index.search('Dijkstra',{},k=k)
    def test_no_gold_task_input(self):
        altered={qid:dict(q,task='unrelated') for qid,q in self.gold.items()}
        a=evaluate(self.index,self.queries,self.facts,self.gold,5)
        b=evaluate(self.index,self.queries,self.facts,altered,5)
        self.assertEqual([r['hits'] for r in a['runs']],[r['hits'] for r in b['runs']])
    def test_evaluation_counts(self):
        a=evaluate(self.index,self.queries,self.facts,self.gold,5)
        self.assertEqual(a['run_count'],24*len(CONFIGS))
        self.assertEqual(len(a['summary']),8)
        for r in a['runs']:
            d=r['diagnostics']
            self.assertAlmostEqual(sum(d[k] for k in ('applicable_precision_at_k','relevant_guarantee_not_met_at_k','relevant_unknown_at_k','irrelevant_at_k','unfilled_at_k')),1)
    def test_no_supported_denominator(self):
        d=applicability_diagnostics([],{'a'},{'a':'unknown'},5)
        self.assertIsNone(d['applicable_recall_at_k']); self.assertIsNone(d['applicable_rr_at_k'])
        self.assertEqual(d['applicable_precision_at_k'],0)
    def test_k_limit(self):
        self.assertEqual(len(self.run_query('Q04',k=1)['hits']),1)
    def test_unknown_not_supported(self):
        out=self.run_query('Q22',k=20)
        a={h['statement_id']:h['condition_check']['status'] for h in out['hits']}
        self.assertEqual(a['APSP-FW'],'unknown'); self.assertEqual(a['APSP-JOHNSON'],'unknown')
    def test_wrong_task_supported_visible(self):
        out=self.run_query('Q04',graph=True)
        self.assertTrue(any(h['candidate_task']!='sssp' and h['condition_check']['status']=='supported' for h in out['hits']))
    def test_bad_query_alignment(self):
        with self.assertRaises(ValidationError): evaluate(self.index,self.queries,{},self.gold,5)

if __name__=='__main__': unittest.main()
