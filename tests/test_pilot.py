import json
import os
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from pilot import run as pilot_run
from pilot import score as pilot_score
from pilot.common import (CONDITIONS, GOLD, build_messages, load_items, load_theorems, parse_answer,
                          user_prompt)
from pilot.verify import verify_all

ITEMS = load_items()
GOLD_BY_QUESTION = {it['question']: it['gold'] for it in ITEMS}
KEYWORD_BY_QUESTION = {it['question']: (it['keywords'] or ['-'])[0] for it in ITEMS}


class FakeOllama(BaseHTTPRequestHandler):
    """Pretends to be Ollama. Its 'model' answers correctly except under plain retrieval (C1),
    where it always says YES, i.e. it misapplies every retrieved theorem."""
    reject_think = False
    truncate = set()   # questions answered with a cut-off reply while num_predict <= 1024
    calls = 0

    def log_message(self, *args):
        pass

    def _send(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._send(200, {'models': [{'name': 'fake:1b', 'digest': 'abc123'}]})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        if 'think' in body and type(self).reject_think:
            return self._send(400, {'error': '"fake:1b" does not support thinking'})
        type(self).calls += 1
        user = body['messages'][-1]['content']
        question = user.split('Question: ', 1)[1]
        gold = GOLD_BY_QUESTION[question]
        if question in type(self).truncate and body['options']['num_predict'] <= 1024:
            return self._send(200, {'message': {'role': 'assistant', 'content': 'Format: ANSWER: YES/NO/DEPENDS. Thinking at length'},
                                    'eval_count': 1024, 'done_reason': 'length'})
        plain_retrieval = 'Retrieved result' in user and 'Hypotheses of' not in user and 'Applicability check' not in user
        answer = 'YES' if plain_retrieval else gold
        reason = '' if answer == 'YES' else f'\nREASON: the condition "{KEYWORD_BY_QUESTION[question]}" decides it.'
        self._send(200, {'message': {'role': 'assistant', 'content': f'Some reasoning.\nANSWER: **{answer}**{reason}'},
                         'eval_count': 12, 'prompt_eval_count': 80, 'done_reason': 'stop'})


class FakeApi(BaseHTTPRequestHandler):
    """Pretends to be an OpenAI-compatible API (like Alibaba Cloud Model Studio). It answers every
    question correctly, but only with the right key."""
    key = 'sk-test-secret'
    list_models = True
    reject_enable_thinking = False
    fail_first = 0      # answer this many chat calls with HTTP 429 first
    truncate = False
    bodies = []

    def log_message(self, *args):
        pass

    def _send(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _authorized(self):
        if self.headers.get('Authorization') != f'Bearer {type(self).key}':
            self._send(401, {'error': {'message': 'Invalid API-key provided.'}})
            return False
        return True

    def do_GET(self):
        if not self._authorized():
            return
        if self.path == '/v1/models' and type(self).list_models:
            return self._send(200, {'object': 'list', 'data': [{'id': 'big-model'}, {'id': 'other-model'}]})
        self._send(404, {'error': {'message': 'not found'}})

    def do_POST(self):
        if not self._authorized():
            return
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        type(self).bodies.append(body)
        if type(self).fail_first > 0:
            type(self).fail_first -= 1
            return self._send(429, {'error': {'message': 'Requests rate limit exceeded'}})
        if 'enable_thinking' in body and type(self).reject_enable_thinking:
            return self._send(400, {'error': {'message': 'Unrecognized request argument supplied: enable_thinking'}})
        question = body['messages'][-1]['content'].split('Question: ', 1)[1]
        if type(self).truncate:
            content, finish = 'Let me think about this at great length', 'length'
        else:
            content, finish = f'ANSWER: {GOLD_BY_QUESTION[question]}\nREASON: it depends on the condition.', 'stop'
        self._send(200, {'id': 'x', 'model': body['model'] + '-2026-12-01', 'system_fingerprint': 'fp_1',
                         'choices': [{'index': 0, 'finish_reason': finish,
                                      'message': {'role': 'assistant', 'content': content}}],
                         'usage': {'prompt_tokens': 90, 'completion_tokens': 15}})


class PilotItemsTest(unittest.TestCase):
    def test_twenty_theorems_sixty_items(self):
        theorems = load_theorems()
        self.assertEqual(len(theorems), 20)
        self.assertEqual(len(ITEMS), 60)
        self.assertEqual(len({it['item_id'] for it in ITEMS}), 60)
        for it in ITEMS:
            self.assertEqual(it['gold'], GOLD[it['variant']])
            if it['variant'] != 'holds':
                self.assertTrue(it['keywords'], it['item_id'])
            self.assertIn(it['target_hypothesis'], it['target_hypothesis'])
        self.assertGreaterEqual(len({t['area'] for t in theorems}), 10)

    def test_every_gold_answer_verifies(self):
        rows = verify_all()
        self.assertEqual(len(rows), 60)
        self.assertEqual([r for r in rows if not r[2]], [])


class ResearchItemsTest(unittest.TestCase):
    PATH = Path(__file__).resolve().parents[1] / 'pilot' / 'items_research.json'

    def test_research_items_verify_and_link_to_mathdb(self):
        theorems = load_theorems(self.PATH)
        self.assertEqual([t['id'] for t in theorems], ['LUR', 'CAS', 'CDF'])
        self.assertTrue(all(isinstance(t['mathdb_id'], int) for t in theorems))
        items = load_items(self.PATH)
        self.assertEqual(len(items), 9)
        self.assertTrue(all(it['keywords'] for it in items if it['variant'] != 'holds'))
        rows = verify_all(theorems)
        self.assertEqual([r for r in rows if not r[2]], [])
        self.assertEqual(set(t['id'] for t in theorems) & set(t['id'] for t in load_theorems()), set())


class MathDBLinksTest(unittest.TestCase):
    def test_every_theorem_has_a_link_record(self):
        links = json.loads((Path(__file__).resolve().parents[1] / 'pilot' / 'mathdb_links.json').read_text(encoding='utf-8'))
        theorems = links['theorems']
        self.assertEqual(set(theorems), {t['id'] for t in load_theorems()})
        for tid, rec in theorems.items():
            self.assertIn(rec['match'], links['match_values'], tid)
            if rec['match'] == 'not found':
                self.assertIsNone(rec['number'], tid)
                self.assertTrue(rec['queries'], tid)
            else:
                self.assertIsInstance(rec['number'], int, tid)
                self.assertIn(rec['statement'], links['statement_values'], tid)


class PromptTest(unittest.TestCase):
    def test_conditions_differ_only_in_supplied_context(self):
        it = next(i for i in ITEMS if i['item_id'] == 'FLT-fails')
        c0, c1, c2, c3 = (user_prompt(it, c) for c in CONDITIONS)
        self.assertNotIn('Fermat', c0)
        self.assertIn(it['statement'], c1)
        self.assertNotIn('Hypotheses of', c1)
        self.assertIn('1. p is a prime number', c2)
        self.assertIn('NOT satisfied', c3)
        self.assertIn(it['target_hypothesis'], c3)
        for text in (c0, c1, c2, c3):
            self.assertTrue(text.endswith('Question: ' + it['question']))

    def test_verdicts_follow_the_variant(self):
        verdicts = {i['variant']: user_prompt(i, 'C3') for i in ITEMS if i['theorem_id'] == 'IVT'}
        self.assertIn('SUPPORTED', verdicts['holds'])
        self.assertIn('GUARANTEE NOT MET', verdicts['fails'])
        self.assertIn('UNKNOWN', verdicts['unspecified'])

    def test_system_prompt_defines_answers(self):
        system = build_messages(ITEMS[0], 'C0')[0]['content']
        for word in ('ANSWER: YES', 'ANSWER: NO', 'ANSWER: DEPENDS'):
            self.assertIn(word, system)

    def test_parse_answer(self):
        cases = {
            'x\nANSWER: YES': 'YES', 'ANSWER: no\nREASON: p not prime': 'NO', '**ANSWER:** DEPENDS': 'DEPENDS',
            'ANSWER: YES\n...\nANSWER: NO': 'NO', '<think>ANSWER: YES</think>\nANSWER: NO': 'NO',
            'reasoning\n**DEPENDS**': 'DEPENDS', 'no final answer here': None, '<think>ANSWER: YES</think>': None,
            'The format is ANSWER: YES/NO/DEPENDS and I am still thinking': None,
            'Format ANSWER: YES / NO / DEPENDS.\nANSWER: NO': 'NO',
            'DEPENDS  \nREASON: continuity on [0, 2] is not given.': 'DEPENDS',
            'YES, if it is continuous.\nREASON: it depends': None,
        }
        for text, expected in cases.items():
            self.assertEqual(parse_answer(text), expected, text)

    def test_mcnemar(self):
        self.assertEqual(pilot_score.mcnemar_exact([(True, False)] * 5), (5, 0, 0.0625))
        self.assertEqual(pilot_score.mcnemar_exact([(True, True)] * 4)[2], 1.0)


class EndToEndTest(unittest.TestCase):
    def setUp(self):
        FakeOllama.reject_think = False
        FakeOllama.calls = 0
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), FakeOllama)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.host = f'http://127.0.0.1:{self.server.server_address[1]}'
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def args(self, *extra):
        return pilot_run.parse_args(['--models', 'fake:1b', '--host', self.host, '--out', str(self.out / 'raw'), *extra])

    def test_run_resume_and_score(self):
        records = pilot_run.run(self.args(), log=lambda *a: None)
        self.assertEqual(len(records), 240)
        self.assertTrue(all(r['answer'] in ('YES', 'NO', 'DEPENDS') for r in records))
        self.assertEqual(pilot_run.run(self.args(), log=lambda *a: None), [])  # resumable: nothing left to do
        self.assertEqual(FakeOllama.calls, 240)

        pilot_score.main(['--raw', str(self.out / 'raw'), '--out', str(self.out), '--quiet'])
        summary = json.loads((self.out / 'summary.json').read_text(encoding='utf-8'))
        g = summary['groups']['fake:1b']['conditions']
        self.assertEqual(g['C0']['misapplied']['rate'], 0)
        self.assertEqual(g['C1']['misapplied']['rate'], 1)
        self.assertEqual(g['C1']['correct_use']['rate'], 1)
        self.assertEqual(g['C2']['it_depends']['rate'], 1)
        self.assertEqual(g['C0']['accuracy']['rate'], 1)
        self.assertEqual(g['C0']['names_hypothesis']['rate'], 1)
        comp = next(c for c in summary['groups']['fake:1b']['comparisons']
                    if c['measure'] == 'misapplied' and c['new'] == 'C1')
        self.assertEqual((comp['items_up'], comp['items_down']), (20, 0))
        self.assertLess(comp['p_exact_mcnemar'], 1e-5)
        md = (self.out / 'summary.md').read_text(encoding='utf-8')
        self.assertIn('20/20 (100%)', md)
        self.assertIn('Y ✗', md)

        # A hand label overrides the automatic parse and survives the rewrite of labels.csv.
        path = self.out / 'labels.csv'
        text = path.read_text(encoding='utf-8-sig').splitlines()
        header = text[0].split(',')
        i = next(n for n, line in enumerate(text) if '|FLT-fails|C1|' in line)
        cells = text[i].split(',')
        cells[header.index('manual_answer')] = 'NO'
        text[i] = ','.join(cells)
        path.write_text('\n'.join(text) + '\n', encoding='utf-8-sig')
        pilot_score.main(['--raw', str(self.out / 'raw'), '--out', str(self.out), '--quiet'])
        summary = json.loads((self.out / 'summary.json').read_text(encoding='utf-8'))
        self.assertEqual(summary['meta']['hand_checked'], 1)
        self.assertEqual(summary['groups']['fake:1b']['conditions']['C1']['misapplied']['k'], 19)
        self.assertIn('|FLT-fails|C1|', path.read_text(encoding='utf-8-sig'))

    def test_retry_truncated_reruns_only_cut_off_replies(self):
        FakeOllama.truncate = {ITEMS[1]['question'], ITEMS[4]['question']}
        try:
            first = pilot_run.run(self.args('--limit', '6', '--conditions', 'C0'), log=lambda *a: None)
            self.assertEqual(sum(1 for r in first if pilot_run.is_truncated(r)), 2)
            self.assertEqual(pilot_run.run(self.args('--limit', '6', '--conditions', 'C0'), log=lambda *a: None), [])
            retry = pilot_run.run(self.args('--limit', '6', '--conditions', 'C0', '--retry-truncated', '--num-predict', '4096'),
                                  log=lambda *a: None)
            self.assertEqual(sorted(r['item_id'] for r in retry), sorted([ITEMS[1]['item_id'], ITEMS[4]['item_id']]))
            self.assertTrue(all(r['answer'] == r['gold'] and r['retry_of_truncated'] for r in retry))
            pilot_score.main(['--raw', str(self.out / 'raw'), '--out', str(self.out), '--quiet'])
            meta = json.loads((self.out / 'summary.json').read_text(encoding='utf-8'))['meta']
            self.assertEqual((meta['n_records'], meta['retried_after_truncation'], meta['truncated_without_answer']), (6, 2, 0))
        finally:
            FakeOllama.truncate = set()

    def test_think_flag_falls_back_when_model_rejects_it(self):
        FakeOllama.reject_think = True
        records = pilot_run.run(self.args('--think', 'on', '--limit', '2', '--conditions', 'C0'), log=lambda *a: None)
        self.assertEqual(len(records), 2)
        self.assertTrue(all(r.get('error') is None and r['think_sent'] is None for r in records))
        self.assertTrue((self.out / 'raw' / 'fake_1b__think.jsonl').exists())

    def test_missing_model_is_reported(self):
        with self.assertRaises(SystemExit) as ctx:
            pilot_run.run(pilot_run.parse_args(['--models', 'nope:7b', '--host', self.host,
                                                '--out', str(self.out / 'raw')]), log=lambda *a: None)
        self.assertIn('ollama pull', str(ctx.exception))


class ApiBackendTest(unittest.TestCase):
    def setUp(self):
        FakeApi.list_models, FakeApi.reject_enable_thinking, FakeApi.fail_first, FakeApi.truncate = True, False, 0, False
        FakeApi.bodies = []
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), FakeApi)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f'http://127.0.0.1:{self.server.server_address[1]}/v1'
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)
        os.environ['PILOT_TEST_KEY'] = FakeApi.key

    def tearDown(self):
        os.environ.pop('PILOT_TEST_KEY', None)
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def args(self, *extra):
        return pilot_run.parse_args(['--backend', 'api', '--api-base', self.base, '--api-key-env', 'PILOT_TEST_KEY',
                                     '--out', str(self.out / 'raw'), *extra])

    def client(self):
        return pilot_run.ApiClient(self.base, FakeApi.key, timeout=10, retry_delays=(0, 0, 0))

    def test_run_and_score_through_the_api(self):
        records = pilot_run.run(self.args('--models', 'big-model', '--limit', '3'), log=lambda *a: None)
        self.assertEqual(len(records), 12)
        self.assertTrue(all(r['answer'] == r['gold'] for r in records))
        r = records[0]
        self.assertEqual((r['backend'], r['served_model'], r['system_fingerprint']), ('api', 'big-model-2026-12-01', 'fp_1'))
        self.assertEqual((r['done_reason'], r['eval_count'], r['options']['num_predict']), ('stop', 15, 4096))
        self.assertNotIn('num_ctx', r['options'])
        body = FakeApi.bodies[0]
        self.assertEqual((body['temperature'], body['seed'], body['max_tokens'], body['enable_thinking']), (0, 0, 4096, False))
        raw = (self.out / 'raw' / 'big-model.jsonl').read_text(encoding='utf-8')
        self.assertNotIn(FakeApi.key, raw)  # the key is never saved
        self.assertEqual(pilot_run.run(self.args('--models', 'big-model', '--limit', '3'), log=lambda *a: None), [])
        pilot_score.main(['--raw', str(self.out / 'raw'), '--out', str(self.out), '--quiet'])
        summary = json.loads((self.out / 'summary.json').read_text(encoding='utf-8'))
        self.assertEqual(summary['groups']['big-model']['conditions']['C1']['accuracy']['rate'], 1)

    def test_missing_or_wrong_key_and_unknown_model(self):
        os.environ.pop('PILOT_TEST_KEY')
        with self.assertRaises(SystemExit) as ctx:
            pilot_run.run(self.args('--models', 'big-model'), log=lambda *a: None)
        self.assertIn('PILOT_TEST_KEY', str(ctx.exception))
        os.environ['PILOT_TEST_KEY'] = 'sk-wrong'
        with self.assertRaises(SystemExit) as ctx:
            pilot_run.run(self.args('--models', 'big-model'), log=lambda *a: None)
        self.assertIn('rejected the key', str(ctx.exception))
        self.assertNotIn('sk-wrong', str(ctx.exception))
        os.environ['PILOT_TEST_KEY'] = FakeApi.key
        with self.assertRaises(SystemExit) as ctx:
            pilot_run.run(self.args('--models', 'no-such-model'), log=lambda *a: None)
        self.assertIn('--list-models', str(ctx.exception))
        lines = []
        self.assertEqual(pilot_run.run(self.args('--list-models'), log=lines.append), [])
        self.assertEqual(lines, ['big-model\nother-model'])

    def test_unlisted_models_rate_limits_and_rejected_field(self):
        FakeApi.list_models = False
        FakeApi.fail_first = 2
        FakeApi.reject_enable_thinking = True
        lines = []
        records = pilot_run.run(self.args('--models', 'anything', '--limit', '2', '--conditions', 'C0'),
                                client=self.client(), log=lines.append)
        self.assertIn('names were not checked', lines[0])
        self.assertEqual(len(records), 2)
        self.assertTrue(all(r.get('error') is None and r['answer'] == r['gold'] for r in records))
        self.assertTrue(all(r['think_sent'] is None for r in records))
        self.assertTrue(all('enable_thinking' not in b for b in FakeApi.bodies[3:]))

    def test_cut_off_reply_counts_as_truncated(self):
        FakeApi.truncate = True
        records = pilot_run.run(self.args('--models', 'big-model', '--limit', '1', '--conditions', 'C0'),
                                log=lambda *a: None)
        self.assertTrue(pilot_run.is_truncated(records[0]))

    def test_think_on_is_refused(self):
        with self.assertRaises(SystemExit):
            pilot_run.run(self.args('--models', 'big-model', '--think', 'on'), log=lambda *a: None)


if __name__ == '__main__':
    unittest.main()
