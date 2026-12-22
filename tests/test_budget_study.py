import unittest,json
from pathlib import Path
from mathgraph.checker import load_corpus,load_jsonl
from mathgraph.graph import load_graph,GraphIndex
from mathgraph.retrieval import LexicalIndex
from mathgraph.budget_study import GRID,rewire,typed_degrees,canonical,adjacency,graph_rank,filter_pool,run
from mathgraph.budget_replay import replay
DATA=Path('archive/data')
class BudgetTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.rs=load_corpus(DATA); cls.records={r['statement_id']:r for r in cls.rs}; cls.graph=load_graph(DATA,cls.rs); cls.edges=list(cls.graph.edges.values()); cls.qs=load_jsonl(DATA/'retrieval_queries.jsonl','query_id'); cls.facts={q['query_id']:q['facts'] for q in load_jsonl(DATA/'query_facts.jsonl','query_id')}
 def test_grid(self): self.assertEqual(len(GRID),8); self.assertTrue(all(k<=b for b,k in GRID))
 def test_rewire_degrees(self):
  for seed in range(100,110):
   es,d=rewire(self.edges,seed); self.assertEqual(typed_degrees(es),typed_degrees(self.edges)); self.assertEqual(len(es),31); self.assertGreater(sum(x['changed_edges'] for x in d.values()),0)
 def test_rewire_deterministic(self): self.assertEqual(rewire(self.edges,100),rewire(list(reversed(self.edges)),100))
 def test_rewire_valid(self):
  es,_=rewire(self.edges,100); self.assertTrue(all(e['source']!=e['target'] and e['synthetic'] and 'source_ids' not in e for e in es)); self.assertEqual(len(es),len({(e['relation'],canonical(e['source'],e['target'],e['relation'])) for e in es}))
 def test_real_lexical_parity(self):
  lex=LexicalIndex(self.rs); prev=GraphIndex(self.rs,self.graph)
  for q in self.qs:
   for m in ('bm25','tfidf'):
    a=graph_rank(lex.search(q['text'],m,20),self.records,adjacency(self.edges),m); b=prev.search(q['text'],m,20); self.assertEqual([(h['statement_id'],h['score']) for h in a],[(h['statement_id'],h['score']) for h in b])
 def test_semantic_parity_saved(self):
  # Full semantic vectors not saved; compare graph boosts only for records whose seed and base scores are known.
  base=[{'statement_id':'SP-DAG','score':.9},{'statement_id':'SP-BF','score':.8},{'statement_id':'SP-BFS','score':.7}]; hits=graph_rank(base,self.records,adjacency(self.edges),'semantic'); h=next(x for x in hits if x['statement_id']=='SP-BF'); self.assertAlmostEqual(h['score'],.8+.35*.9)
 def test_filter(self):
  q=self.qs[3]; rank=GraphIndex(self.rs,self.graph).search(q['text'],'bm25',20)
  hits=filter_pool(self.records,rank,q['text'],self.facts[q['query_id']],3,3,'checked'); self.assertTrue(all(h['base_rank']<=3 and h['condition_check']['status']!='guarantee_not_met' for h in hits)); self.assertEqual([h['statement_id'] for h in hits],['SP-DAG'])
 def test_scope_retains_contradictions(self):
  q=self.qs[3]; rank=GraphIndex(self.rs,self.graph).search(q['text'],'bm25',20); hits=filter_pool(self.records,rank,q['text'],self.facts[q['query_id']],3,3,'scope'); self.assertEqual(len(hits),3); self.assertEqual(sum(h['condition_check']['status']=='guarantee_not_met' for h in hits),2)
 def test_offline_counts(self):
  r=run(DATA); self.assertEqual(r['run_count'],16128); self.assertEqual(len(r['rankings']),672); self.assertIsNone(r['embedding'])
 def test_replay(self):
  r=replay(DATA,Path('archive/results/windows-v0.8.2-full.json')); self.assertEqual(r['run_count'],720); self.assertTrue(all(x['budget']<=5 for x in r['runs']))
