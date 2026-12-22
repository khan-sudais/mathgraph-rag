import json
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock
from mathgraph.checker import load_corpus, load_jsonl
from mathgraph.graph import load_graph
from mathgraph.scope_search import ScopeIndex
from mathgraph.llm_search import answer, propose_rewrite, validate_order, ollama_chat, URL

class LLMTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data=Path('archive/data'); records=load_corpus(data)
        cls.index=ScopeIndex(records,load_graph(data,records))
        cls.sources={r['source_id']:r for r in load_jsonl(data/'sources.jsonl','source_id')}
        cls.q={r['query_id']:r['text'] for r in load_jsonl(data/'retrieval_queries.jsonl','query_id')}

    def run_answer(self, q='Q04', **kw):
        return answer(self.index,self.sources,self.q[q],graph=True,**kw)

    def test_offline(self):
        r=self.run_answer(); self.assertEqual(r['model']['status'],'disabled'); self.assertEqual(len(r['answer']['recommendations']),2)
    def test_valid_order(self):
        r=self.run_answer(model='test',chat=lambda *a: ('{"ordered_ids":["SP-BF","SP-DAG"]}',{})); self.assertEqual(r['model']['status'],'accepted_order'); self.assertEqual([i['statement_id'] for i in r['answer']['recommendations']],['SP-BF','SP-DAG'])
    def test_rejected_id(self):
        r=self.run_answer(model='test',chat=lambda *a: ('{"ordered_ids":["SP-BF","SP-DIJKSTRA"]}',{})); self.assertEqual(r['model']['status'],'fallback'); self.assertEqual(r['answer'],self.run_answer()['answer'])
    def test_missing_id(self):
        with self.assertRaises(ValueError): validate_order('{"ordered_ids":["a"]}',['a','b'])
    def test_duplicate_id(self):
        with self.assertRaises(ValueError): validate_order('{"ordered_ids":["a","a"]}',['a','b'])
    def test_extra_field(self):
        with self.assertRaises(ValueError): validate_order('{"ordered_ids":["a"],"claim":"false"}',['a'])
    def test_duplicate_json_key(self):
        with self.assertRaises(ValueError): validate_order('{"ordered_ids":["b"],"ordered_ids":["a"]}',['a'])
    def test_malformed_response(self):
        r=self.run_answer(model='test',chat=lambda *a: ('not json',{})); self.assertEqual(r['model']['status'],'fallback')
    def test_connection_failure(self):
        def fail(*a): raise OSError('offline')
        r=self.run_answer(model='test',chat=fail); self.assertEqual(r['model']['status'],'fallback'); self.assertEqual(r['answer'],self.run_answer()['answer'])
    def test_unknown_skips_model(self):
        def fail(*a): self.fail('model should not be called')
        r=self.run_answer('Q22',model='test',chat=fail); self.assertEqual(r['model']['status'],'skipped_no_supported_results'); self.assertEqual(len(r['answer']['conditional']),2); self.assertFalse(r['answer']['recommendations'])
    def test_conflict_skips_model(self):
        def fail(*a): self.fail('model should not be called')
        r=answer(self.index,self.sources,'Find single-source shortest distances. Negative edge. All edge weights are nonnegative.',model='test',chat=fail); self.assertEqual(r['answer']['outcome'],'clarify_conflict'); self.assertFalse(r['answer']['recommendations'])
    def test_sources(self):
        for item in self.run_answer()['answer']['recommendations']:
            self.assertTrue(item['sources']); self.assertEqual(item['sources'],[self.sources[s] for s in self.index.records[item['statement_id']]['source_ids']])
    def test_rewrite_is_never_executed(self):
        r=propose_rewrite('Find distances from a node in my graph.','test',chat=lambda *a: ('{"rewrite":"Find single-source shortest distances. DAG."}',{})); self.assertEqual(r['status'],'review_required'); self.assertFalse(r['confirmed']); self.assertEqual(r['recommendations'],[])
    def test_bad_rewrite(self):
        r=propose_rewrite('Help me.','test',chat=lambda *a: ('{"rewrite":"Assume something."}',{})); self.assertEqual(r['status'],'unusable_rewrite')
    def test_rewrite_conflict(self):
        r=propose_rewrite('Find single-source shortest distances. Negative edge. All edge weights are nonnegative.','test',chat=lambda *a: self.fail('should not call model')); self.assertEqual(r['status'],'blocked_conflict')
    def test_rewrite_parsed(self):
        r=propose_rewrite(self.q['Q04'],'test',chat=lambda *a: self.fail('should not call model')); self.assertEqual(r['status'],'not_needed')
    def test_cloud_tag_rejected(self):
        with self.assertRaises(ValueError): ollama_chat('model:cloud',[],{})
    def test_http_contract(self):
        with patch('mathgraph.llm_search.build_opener') as op:
            stream=op.return_value.open.return_value.__enter__.return_value
            stream.read.return_value=b'{"done":true,"done_reason":"stop","model":"test","message":{"content":"{}"}}'
            raw,meta=ollama_chat('test',[],{'type':'object'},10)
            req=op.return_value.open.call_args.args[0]; payload=json.loads(req.data)
            self.assertEqual(req.full_url,URL); self.assertFalse(payload['stream']); self.assertEqual(payload['format'],{'type':'object'}); self.assertEqual(raw,'{}'); self.assertEqual(meta['reported_model'],'test')
    def test_http_incomplete(self):
        with patch('mathgraph.llm_search.build_opener') as op:
            op.return_value.open.return_value.__enter__.return_value.read.return_value=b'{"done":false}'
            with self.assertRaises(ValueError): ollama_chat('test',[],{})
    def test_all_development_membership_preserved(self):
        from mathgraph.natural_search import search
        for text in self.q.values():
            base=search(self.index,text,graph=True)
            def reverse(model,messages,schema,timeout):
                ids=schema['properties']['ordered_ids']['items']['enum']; return json.dumps({'ordered_ids':list(reversed(ids))}),{}
            r=answer(self.index,self.sources,text,graph=True,model='mock',chat=reverse)
            self.assertEqual(set(base['recommendation_ids']),{i['statement_id'] for i in r['answer']['recommendations']}); self.assertEqual(base['outcome'],r['answer']['outcome'])
