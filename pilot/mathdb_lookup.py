"""Find the pilot's theorems on MathDB through its Data API, with as few requests as possible.

The key is read from the MATHDB_API_KEY environment variable. It is sent only to MathDB and
is never printed or saved. Every answer is cached in pilot/mathdb_cache/, which git ignores,
so no request is ever sent twice. A daily budget stays below the free-trial limits
(300 requests and 1,000 records a day, reset at 00:00 UTC).

    python -m pilot.mathdb_lookup terms               # dataset terms; no key needed
    python -m pilot.mathdb_lookup search --dry-run    # list the planned requests; sends nothing
    python -m pilot.mathdb_lookup search              # title search; writes candidates.md
    python -m pilot.mathdb_lookup fetch 123 456       # full entries with tags; writes entries.md
"""
import argparse
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from .common import PILOT

BASE = 'https://mathdb.com'
CACHE = PILOT / 'mathdb_cache'
KEY_ENV = 'MATHDB_API_KEY'
USER_AGENT = 'mathgraph-rag-pilot/1.0 (research lookup)'

# Title searches for the 20 pilot theorems. The API matches any part of a title (case-insensitive)
# and lists matches in number order. Theorem entries have high numbers, so a broad query such as
# 'Rolle' can fill its first page with other titles ('controlled', 'Roller'); a specific query
# goes first.
THEOREM_QUERIES = {
    'FLT': ['little theorem', 'Fermat'],
    'EIS': ["Eisenstein's criterion", 'Eisenstein'],
    'CAU': ["Cauchy's theorem", 'Cauchy'],
    'INV': ['invertible matri', 'determinant'],
    'FTA': ['fundamental theorem of algebra'],
    'SPEC': ['spectral theorem'],
    'CLEB': ['cubic surface', 'Clebsch'],
    'IVT': ['intermediate value'],
    'ROLLE': ["Rolle's theorem", 'Rolle', 'mean value theorem'],
    'BAN': ['Banach fixed', 'contraction'],
    'BRO': ['Brouwer'],
    'PIC': ['Lindel', 'Picard'],
    'DCT': ['dominated convergence'],
    'FUB': ['Fubini'],
    'ALT': ['alternating series', 'Leibniz'],
    'LHOP': ['pital'],
    'SLLN': ['law of large numbers'],
    'HB': ['Heine'],
    'DIJ': ['Dijkstra', 'shortest path'],
    'KON': ['Egerv', 'Kőnig', 'König', 'Konig'],
}

# Research-level entries close to the pilot's one research item (rationality over non-closed fields).
RESEARCH_QUERIES = {
    'RES': ['rational surface', 'unirational', 'rationality', 'Lüroth', 'Luroth', 'Castelnuovo',
            'cubic threefold', 'cubic fourfold', 'Clemens', 'Hasse principle', 'Manin obstruction',
            'rationally connected'],
}


class Stop(Exception):
    """A reason to stop sending requests."""


class MathDB:
    def __init__(self, key=None, base=BASE, cache=CACHE, delay=2.5, max_requests=250, max_records=900,
                 timeout=30, log=print, sleep=time.sleep):
        self._key = key
        self.base = base.rstrip('/')
        self.cache = Path(cache)
        self.delay = delay
        self.max_requests = max_requests
        self.max_records = max_records
        self.timeout = timeout
        self.log = log
        self.sleep = sleep
        self.sent = 0
        self._last = 0.0
        (self.cache / 'http').mkdir(parents=True, exist_ok=True)
        self.usage_path = self.cache / 'usage.json'

    # --- daily usage, counted per UTC day like MathDB's limits
    def _usage(self):
        if self.usage_path.exists():
            return json.loads(self.usage_path.read_text(encoding='utf-8'))
        return {}

    def today(self):
        day = datetime.now(timezone.utc).strftime('%Y-%m-%d')
        return day, self._usage().get(day, {'requests': 0, 'records': 0})

    def _count(self, records):
        day, used = self.today()
        usage = self._usage()
        usage[day] = {'requests': used['requests'] + 1, 'records': used['records'] + records}
        self.usage_path.write_text(json.dumps(usage, indent=2) + '\n', encoding='utf-8')

    # --- requests
    def cache_file(self, path, params):
        key = json.dumps([path, sorted((params or {}).items())], ensure_ascii=False)
        return self.cache / 'http' / (hashlib.sha256(key.encode('utf-8')).hexdigest()[:24] + '.json')

    def is_cached(self, path, params=None):
        return self.cache_file(path, params).exists()

    def get(self, path, params=None, auth=True):
        file = self.cache_file(path, params)
        if file.exists():
            return json.loads(file.read_text(encoding='utf-8'))['response']
        if auth and not self._key:
            raise Stop(f'No key. In PowerShell: $env:{KEY_ENV} = Read-Host "MathDB key"')
        _, used = self.today()
        if used['requests'] >= self.max_requests or used['records'] >= self.max_records:
            raise Stop(f"Today's budget is used up ({used['requests']} requests, {used['records']} records). "
                       'Run the same command again after 00:00 UTC; finished requests are kept.')
        url = self.base + path + ('?' + urllib.parse.urlencode(params) if params else '')
        headers = {'Accept': 'application/json', 'User-Agent': USER_AGENT}
        if auth:
            headers['Authorization'] = f'Bearer {self._key}'
        for attempt in range(2):
            wait = self.delay - (time.monotonic() - self._last)
            if wait > 0:
                self.sleep(wait)
            self._last = time.monotonic()
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=self.timeout) as r:
                    body = json.loads(r.read().decode('utf-8'))
                break
            except urllib.error.HTTPError as e:
                text = e.read().decode('utf-8', 'replace')
                self._count(0)
                self.sent += 1
                try:
                    detail = json.loads(text).get('detail', text[:200])
                except ValueError:
                    detail = None
                if e.code == 429 and attempt == 0:
                    after = (e.headers or {}).get('Retry-After', '60')
                    seconds = int(after) if str(after).isdigit() else 60
                    if seconds > 120:
                        raise Stop(f'MathDB asks to wait {seconds} s (rate limit). Run the command again later.')
                    self.log(f'  rate limit: waiting {seconds} s')
                    self.sleep(seconds)
                    continue
                if detail is None:
                    raise Stop(f'MathDB returned HTTP {e.code} with a web page instead of data. Its bot protection '
                               'may have blocked the request. Execution stopped; verify access with MathDB before retrying.')
                if e.code == 404:
                    return None
                meaning = {401: 'the key is missing, wrong or revoked', 403: 'no active plan',
                           422: 'the request is invalid', 429: 'too many requests'}.get(e.code, 'error')
                raise Stop(f'MathDB returned HTTP {e.code} ({meaning}): {detail}')
            except urllib.error.URLError as e:
                raise Stop(f'Cannot reach {self.base}: {e.reason}')
        records = len(body.get('items', [])) if isinstance(body, dict) and 'items' in body else (1 if auth else 0)
        self._count(records)
        self.sent += 1
        file.write_text(json.dumps({'path': path, 'params': params, 'auth': auth,
                                    'fetched_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
                                    'response': body}, ensure_ascii=False, indent=1), encoding='utf-8')
        return body


def curly(query):
    return query.replace("'", '\u2019')


def one_line(text, n=220):
    text = ' '.join(str(text or '').split())
    return text if len(text) <= n else text[:n - 1] + '…'


def plan_requests(groups, limit):
    """The first page of every query; later pages and apostrophe variants depend on the answers."""
    return [(gid, q, {'q': q, 'limit': limit}) for gid, queries in groups.items() for q in queries]


def search(client, groups, pages=1, limit=20):
    found = {}
    for gid, queries in groups.items():
        found[gid] = []
        for query in queries:
            variants = [query] + ([curly(query)] if "'" in query else [])
            for variant in variants:
                items, cursor, more = [], None, False
                for page in range(pages):
                    params = {'q': variant, 'limit': limit}
                    if cursor is not None:
                        params['after'] = cursor
                    body = client.get('/api/data/problems', params) or {}
                    items += body.get('items', [])
                    cursor = body.get('next_cursor')
                    more = cursor is not None
                    if not more:
                        break
                found[gid].append({'query': variant, 'items': items, 'more': more})
                if items:
                    break  # the curly-apostrophe variant is needed only when the plain one finds nothing
            client.log(f'  {gid:<6} "{query}": {len(found[gid][-1]["items"])} found'
                       + (' (more pages)' if found[gid][-1]['more'] else ''))
    return found


def write_candidates(found, items_by_theorem, path):
    lines = ['# MathDB candidates', '',
             f"Generated {datetime.now(timezone.utc).isoformat(timespec='seconds')} by "
             '`python -m pilot.mathdb_lookup search`. Title search only; matches are listed in MathDB number order.', '']
    for gid, results in found.items():
        name = items_by_theorem.get(gid, 'research-level search')
        lines += [f'## {gid}: {name}', '']
        for res in results:
            lines.append(f'Query "{res["query"]}": {len(res["items"])} found'
                         + (', more pages not fetched' if res['more'] else ''))
            for it in res['items']:
                lines.append(f"- **#{it.get('number')}** {one_line(it.get('title'), 120)} "
                             f"[{it.get('post_type')}, {it.get('status')}]: {one_line(it.get('statement'))}")
            lines.append('')
    Path(path).write_text('\n'.join(lines) + '\n', encoding='utf-8')


def write_entries(entries, path):
    lines = ['# MathDB entries', '']
    for number, e in entries:
        if e is None:
            lines += [f'## #{number}: not found', '']
            continue
        tags = ', '.join(t.get('name', str(t)) if isinstance(t, dict) else str(t) for t in e.get('tags') or [])
        refs = e.get('references')
        lines += [f"## #{e.get('number')}: {e.get('title')}", '',
                  f"- Type: {e.get('post_type')}; status: {e.get('status')}; tags: {tags or '-'}",
                  f"- Source: {e.get('source_name') or '-'} {e.get('source_url') or ''}".rstrip(), '',
                  str(e.get('statement') or '').strip(), '']
        if refs:
            lines += ['References:', '', (json.dumps(refs, ensure_ascii=False, indent=1)
                                          if not isinstance(refs, str) else refs), '']
    Path(path).write_text('\n'.join(lines) + '\n', encoding='utf-8')


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('command', choices=('terms', 'search', 'fetch'))
    p.add_argument('numbers', nargs='*', type=int, help='problem numbers, for fetch')
    p.add_argument('--only', default='', help='comma-separated ids, e.g. CAU,KON or RES (search)')
    p.add_argument('--no-research', action='store_true', help='search only the 20 pilot theorems')
    p.add_argument('--pages', type=int, default=1, help='pages per query (default 1)')
    p.add_argument('--limit', type=int, default=20, help='records per page; the free trial allows up to 20')
    p.add_argument('--dry-run', action='store_true', help='list the requests that would be sent, and exit')
    p.add_argument('--delay', type=float, default=2.5, help='seconds between requests (default 2.5, i.e. 24 a minute)')
    p.add_argument('--max-requests', type=int, default=250, help='stop at this many requests today (trial: 300)')
    p.add_argument('--max-records', type=int, default=900, help='stop at this many records today (trial: 1,000)')
    p.add_argument('--cache', type=Path, default=CACHE)
    p.add_argument('--base', default=BASE, help=argparse.SUPPRESS)
    return p.parse_args(argv)


def main(argv=None, log=print, sleep=time.sleep):
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    args = parse_args(argv)
    groups = dict(THEOREM_QUERIES) if args.no_research else {**THEOREM_QUERIES, **RESEARCH_QUERIES}
    wanted = {x.strip() for x in args.only.split(',') if x.strip()}
    if wanted:
        unknown = wanted - set(THEOREM_QUERIES) - set(RESEARCH_QUERIES)
        if unknown:
            log(f'Unknown id(s): {sorted(unknown)}')
            return 2
        groups = {g: q for g, q in {**THEOREM_QUERIES, **RESEARCH_QUERIES}.items() if g in wanted}
    client = MathDB(os.environ.get(KEY_ENV, '').strip() or None, args.base, args.cache, args.delay,
                    args.max_requests, args.max_records, log=log, sleep=sleep)
    day, used = client.today()
    try:
        if args.command == 'terms':
            body = client.get('/api/datasets', auth=False)
            out = args.cache / 'terms.json'
            out.write_text(json.dumps(body, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            log(f'Saved the snapshot list and its terms to {out}')
        elif args.command == 'search':
            plan = plan_requests(groups, args.limit)
            new = [p for p in plan if not client.is_cached('/api/data/problems', p[2])]
            if args.dry_run:
                for gid, q, _ in plan:
                    log(f'  {gid:<6} "{q}"')
                log(f'{len(plan)} queries; {len(new)} not cached yet, so about {len(new)} requests '
                    f'(a few more if a query with an apostrophe finds nothing, or with --pages > 1). '
                    f'Used today ({day} UTC): {used["requests"]} requests, {used["records"]} records.')
                return 0
            log(f'Searching {len(plan)} queries ({len(new)} not cached yet)...')
            found = search(client, groups, args.pages, args.limit)
            from .common import load_theorems
            names = {t['id']: t['name'] for t in load_theorems()}
            write_candidates(found, names, args.cache / 'candidates.md')
            (args.cache / 'candidates.json').write_text(json.dumps(found, ensure_ascii=False, indent=1) + '\n',
                                                        encoding='utf-8')
            log(f"Wrote {args.cache / 'candidates.md'}")
        else:
            if not args.numbers:
                log('Give the problem numbers to fetch, e.g.: python -m pilot.mathdb_lookup fetch 123 456')
                return 2
            entries = [(n, client.get(f'/api/data/problems/{n}')) for n in args.numbers]
            out = args.cache / 'entries.md'
            write_entries(entries, out)
            log(f'Wrote {out}')
    except Stop as e:
        log(f'Stopped: {e}')
        return 1
    finally:
        day, used = client.today()
        log(f'Requests sent this run: {client.sent}. Used today ({day} UTC): '
            f'{used["requests"]} requests, {used["records"]} records.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
