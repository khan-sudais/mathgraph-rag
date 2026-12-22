import json
import os
import tempfile
import threading
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from pilot import mathdb_lookup as mdb

KEY = 'mdb_test_secret_key'
PROBLEMS = [
    {'number': n, 'title': title, 'statement': f'Statement of {title}.', 'post_type': 'theorem', 'status': 'solved'}
    for n, title in enumerate([
        'Cauchy\u2019s theorem for finite groups', 'Cauchy–Schwarz inequality', 'Cauchy integral formula',
        'Smooth cubic surfaces are rational (Clebsch)', 'Unirational threefolds', 'Unirational surfaces in characteristic p',
        'Unirational varieties over finite fields'], start=1)
]


class FakeMathDB(BaseHTTPRequestHandler):
    """Pretends to be MathDB's Data API: title search with cursor paging, entries, snapshot list."""
    requests = []
    rate_limit_once = False
    html_403 = False

    def log_message(self, *args):
        pass

    def _send(self, code, body, headers=None, html=False):
        data = (body if html else json.dumps(body)).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'text/html' if html else 'application/json')
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        params = dict(urllib.parse.parse_qsl(url.query))
        cls = type(self)
        cls.requests.append((url.path, params, self.headers.get('Authorization')))
        if cls.html_403:
            return self._send(403, '<html>Just a moment...</html>', html=True)
        if url.path == '/api/datasets':
            return self._send(200, [{'id': 's1', 'label': 'Dec 2026', 'terms': 'CC BY 4.0; credit original sources'}])
        if self.headers.get('Authorization') != f'Bearer {KEY}':
            return self._send(401, {'detail': 'Invalid API key'})
        if cls.rate_limit_once:
            cls.rate_limit_once = False
            return self._send(429, {'detail': 'Too many requests'}, {'Retry-After': '0'})
        if url.path == '/api/data/problems':
            q = params.get('q', '').lower()
            limit, after = int(params.get('limit', 100)), int(params.get('after', 0))
            hits = [p for p in PROBLEMS if q in p['title'].lower() and p['number'] > after]
            page = hits[:limit]
            nxt = page[-1]['number'] if len(hits) > limit else None
            return self._send(200, {'items': page, 'next_cursor': nxt})
        if url.path.startswith('/api/data/problems/'):
            n = int(url.path.rsplit('/', 1)[1])
            for p in PROBLEMS:
                if p['number'] == n:
                    return self._send(200, {**p, 'tags': [{'name': 'algebraic geometry'}], 'references': ['Clebsch 1866']})
            return self._send(404, {'detail': 'Not found'})
        self._send(404, {'detail': 'Not found'})


class MathDBLookupTest(unittest.TestCase):
    def setUp(self):
        FakeMathDB.requests, FakeMathDB.rate_limit_once, FakeMathDB.html_403 = [], False, False
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), FakeMathDB)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f'http://127.0.0.1:{self.server.server_address[1]}'
        self.tmp = tempfile.TemporaryDirectory()
        self.cache = Path(self.tmp.name)
        os.environ[mdb.KEY_ENV] = KEY
        self.lines, self.sleeps = [], []

    def tearDown(self):
        os.environ.pop(mdb.KEY_ENV, None)
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def run_cli(self, *args):
        return mdb.main([*args, '--base', self.base, '--cache', str(self.cache), '--delay', '0'],
                        log=self.lines.append, sleep=self.sleeps.append)

    def cached_text(self):
        return ''.join(p.read_text(encoding='utf-8') for p in self.cache.rglob('*') if p.is_file())

    def test_dry_run_sends_nothing(self):
        self.assertEqual(self.run_cli('search', '--dry-run'), 0)
        self.assertEqual(FakeMathDB.requests, [])
        n = sum(len(q) for q in mdb.THEOREM_QUERIES.values()) + sum(len(q) for q in mdb.RESEARCH_QUERIES.values())
        self.assertIn(f'{n} queries', self.lines[-2])

    def test_search_uses_curly_apostrophe_only_when_needed_and_caches(self):
        self.assertEqual(self.run_cli('search', '--only', 'CAU,CLEB'), 0)
        queries = [r[1]['q'] for r in FakeMathDB.requests]
        self.assertEqual(queries, ["Cauchy's theorem", 'Cauchy\u2019s theorem', 'Cauchy', 'cubic surface', 'Clebsch'])
        md = (self.cache / 'candidates.md').read_text(encoding='utf-8')
        self.assertIn('## CAU: Cauchy', md)
        self.assertIn('**#1** Cauchy\u2019s theorem for finite groups [theorem, solved]', md)
        self.assertIn('**#4** Smooth cubic surfaces are rational (Clebsch)', md)
        self.assertNotIn(KEY, self.cached_text())  # the key is never saved
        usage = json.loads((self.cache / 'usage.json').read_text(encoding='utf-8'))
        self.assertEqual(list(usage.values())[0], {'requests': 5, 'records': 1 + 3 + 1 + 1})
        FakeMathDB.requests = []
        self.assertEqual(self.run_cli('search', '--only', 'CAU,CLEB'), 0)
        self.assertEqual(FakeMathDB.requests, [])  # everything came from the cache

    def test_pages_follow_the_cursor(self):
        self.run_cli('search', '--only', 'RES', '--limit', '2', '--pages', '2')
        unirational = [r[1] for r in FakeMathDB.requests if r[1]['q'] == 'unirational']
        self.assertEqual(unirational, [{'q': 'unirational', 'limit': '2'}, {'q': 'unirational', 'limit': '2', 'after': '6'}])
        found = json.loads((self.cache / 'candidates.json').read_text(encoding='utf-8'))
        res = next(r for r in found['RES'] if r['query'] == 'unirational')
        self.assertEqual([i['number'] for i in res['items']], [5, 6, 7])
        self.assertFalse(res['more'])

    def test_rate_limit_waits_once(self):
        FakeMathDB.rate_limit_once = True
        self.assertEqual(self.run_cli('search', '--only', 'CLEB'), 0)
        self.assertIn(0, self.sleeps)
        self.assertEqual(len(FakeMathDB.requests), 3)

    def test_budget_stops_before_the_limit(self):
        self.assertEqual(self.run_cli('search', '--only', 'CAU', '--max-requests', '2'), 1)
        self.assertEqual(len(FakeMathDB.requests), 2)
        self.assertTrue(any("budget is used up" in line for line in self.lines))

    def test_wrong_key_and_bot_protection_stop_plainly(self):
        os.environ[mdb.KEY_ENV] = 'mdb_wrong'
        self.assertEqual(self.run_cli('search', '--only', 'FLT'), 1)
        stop = next(line for line in self.lines if line.startswith('Stopped'))
        self.assertIn('missing, wrong or revoked', stop)
        self.assertNotIn('mdb_wrong', '\n'.join(self.lines))
        os.environ[mdb.KEY_ENV] = KEY
        FakeMathDB.html_403 = True
        self.lines = []
        self.assertEqual(self.run_cli('search', '--only', 'FLT'), 1)
        self.assertTrue(any('bot protection' in line for line in self.lines))
        os.environ.pop(mdb.KEY_ENV)
        FakeMathDB.html_403, FakeMathDB.requests, self.lines = False, [], []
        self.assertEqual(self.run_cli('search', '--only', 'IVT'), 1)
        self.assertEqual(FakeMathDB.requests, [])
        self.assertTrue(any('Read-Host' in line for line in self.lines))

    def test_fetch_and_terms(self):
        self.assertEqual(self.run_cli('fetch', '4', '99'), 0)
        md = (self.cache / 'entries.md').read_text(encoding='utf-8')
        self.assertIn('## #4: Smooth cubic surfaces are rational (Clebsch)', md)
        self.assertIn('tags: algebraic geometry', md)
        self.assertIn('## #99: not found', md)
        self.assertEqual(self.run_cli('terms'), 0)
        self.assertIsNone(FakeMathDB.requests[-1][2])  # no key is sent where none is needed
        self.assertIn('CC BY 4.0', (self.cache / 'terms.json').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
