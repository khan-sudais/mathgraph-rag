"""Regression tests for the v0.8.1 request and termination diagnostics."""
import json
import unittest
from pathlib import Path
from unittest.mock import patch
from mathgraph.checker import load_corpus, load_jsonl
from mathgraph.graph import load_graph
from mathgraph.scope_search import ScopeIndex
from mathgraph.llm_search import answer, propose_rewrite, ollama_chat, ModelResponseError, NUM_PREDICT

class HotfixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d=Path('archive/data'); r=load_corpus(d)
        cls.index=ScopeIndex(r,load_graph(d,r))
        cls.sources={s['source_id']:s for s in load_jsonl(d/'sources.jsonl','source_id')}
    text='Find single-source shortest distances. Negative edge; DAG.'
    def mock_body(self, op, body):
        op.return_value.open.return_value.__enter__.return_value.read.return_value=json.dumps(body).encode()
    def test_request_think_and_budget(self):
        with patch('mathgraph.llm_search.build_opener') as op:
            self.mock_body(op,{'done':True,'done_reason':'stop','message':{'content':'{}'}})
            _,meta=ollama_chat('local',[],{})
            payload=json.loads(op.return_value.open.call_args.args[0].data)
            self.assertIs(payload['think'],False); self.assertEqual(payload['options']['num_predict'],2048)
            self.assertIs(meta['requested_think'],False); self.assertEqual(meta['requested_num_predict'],NUM_PREDICT)
    def test_length_rejected_even_valid_json(self):
        with patch('mathgraph.llm_search.build_opener') as op:
            self.mock_body(op,{'done':True,'done_reason':'length','eval_count':2048,'message':{'content':'{"ordered_ids":["SP-DAG","SP-BF"]}','thinking':'x'*50}})
            with self.assertRaises(ModelResponseError) as e: ollama_chat('local',[],{})
            self.assertEqual(e.exception.metadata['done_reason'],'length')
            self.assertEqual(e.exception.metadata['eval_count'],2048)
            self.assertEqual(e.exception.metadata['thinking_chars'],50)
            self.assertNotIn('thinking',e.exception.metadata)
    def test_fallback_keeps_answer_and_metadata(self):
        base=answer(self.index,self.sources,self.text,graph=True)
        with patch('mathgraph.llm_search.build_opener') as op:
            self.mock_body(op,{'done':True,'done_reason':'length','message':{'content':''}})
            r=answer(self.index,self.sources,self.text,graph=True,model='local')
            self.assertEqual(r['answer'],base['answer']); self.assertEqual(r['model']['status'],'fallback')
            self.assertEqual(r['model']['metadata']['done_reason'],'length')
    def test_empty_content_rejected(self):
        with patch('mathgraph.llm_search.build_opener') as op:
            self.mock_body(op,{'done':True,'done_reason':'stop','message':{'content':'  ','thinking':'x'}})
            with self.assertRaises(ModelResponseError) as e: ollama_chat('local',[],{})
            self.assertEqual(e.exception.metadata['content_chars'],2)
    def test_non_object_rejected(self):
        with patch('mathgraph.llm_search.build_opener') as op:
            self.mock_body(op,[])
            with self.assertRaises(ValueError): ollama_chat('local',[],{})
    def test_rewrite_fallback_metadata(self):
        with patch('mathgraph.llm_search.build_opener') as op:
            self.mock_body(op,{'done':False,'message':{'content':''}})
            r=propose_rewrite('Which algorithm works?', 'local')
            self.assertEqual(r['status'],'fallback'); self.assertFalse(r['confirmed']); self.assertEqual(r['recommendations'],[])
            self.assertIs(r['metadata']['done'],False)
    def test_bad_order_retains_transport_metadata(self):
        r=answer(self.index,self.sources,self.text,graph=True,model='local',chat=lambda *a: ('{"ordered_ids":["SP-DIJKSTRA"]}',{'done_reason':'stop'}))
        self.assertEqual(r['model']['status'],'fallback'); self.assertEqual(r['model']['metadata']['done_reason'],'stop')
    def test_bad_rewrite_retains_transport_metadata(self):
        r=propose_rewrite('Which algorithm works?', 'local',chat=lambda *a: ('not json',{'done_reason':'stop'}))
        self.assertEqual(r['status'],'fallback'); self.assertEqual(r['metadata']['done_reason'],'stop')
    def test_complete_order_accepted(self):
        with patch('mathgraph.llm_search.build_opener') as op:
            self.mock_body(op,{'done':True,'done_reason':'stop','model':'local','eval_count':20,'message':{'content':'{"ordered_ids":["SP-BF","SP-DAG"]}'}})
            r=answer(self.index,self.sources,self.text,graph=True,model='local')
            self.assertEqual(r['model']['status'],'accepted_order'); self.assertEqual(r['model']['metadata']['eval_count'],20)
            self.assertEqual([x['statement_id'] for x in r['answer']['recommendations']],['SP-BF','SP-DAG'])
