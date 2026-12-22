"""Ask models every pilot item under every condition, and save the raw replies.

Models run either locally in Ollama (the default) or through an OpenAI-compatible API such as
Alibaba Cloud Model Studio (--backend api; the key is read from an environment variable).

Example (PowerShell or bash, from the repository root):
    python -m pilot.run --models qwen3.5:4b-q4_K_M --limit 4      # quick smoke test
    python -m pilot.run --models qwen3.5:4b-q4_K_M,qwen3.5:9b-q4_K_M
    python -m pilot.run --backend api --list-models
    python -m pilot.run --backend api --models qwen3-max

Replies are appended to pilot/results/raw/<model>.jsonl. The run is resumable: rerun the
same command after an interruption and finished calls are skipped.
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from .common import (CONDITIONS, ITEMS, RESULTS, build_messages, file_sha256, load_items,
                     messages_sha256, parse_answer)

DEFAULT_HOST = 'http://localhost:11434'
DEFAULT_API_BASE = 'https://dashscope-intl.aliyuncs.com/compatible-mode/v1'  # Alibaba Cloud Model Studio, international
DEFAULT_API_KEY_ENV = 'DASHSCOPE_API_KEY'


class Ollama:
    """Minimal client for Ollama's /api/chat, using only the standard library."""

    def __init__(self, host=DEFAULT_HOST, timeout=600):
        self.host = host.rstrip('/')
        self.timeout = timeout
        # Ignore any HTTP(S)_PROXY settings: Ollama runs on this machine.
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def _post(self, path, body):
        req = urllib.request.Request(self.host + path, data=json.dumps(body).encode('utf-8'),
                                     headers={'Content-Type': 'application/json'})
        try:
            with self.opener.open(req, timeout=self.timeout) as r:
                return json.loads(r.read().decode('utf-8'))
        except urllib.error.HTTPError as e:
            detail = e.read().decode('utf-8', 'replace')
            raise RuntimeError(f'Ollama returned HTTP {e.code}: {detail}') from None

    def tags(self):
        with self.opener.open(self.host + '/api/tags', timeout=30) as r:
            return json.loads(r.read().decode('utf-8')).get('models', [])

    def list_models(self):
        return {m['name']: m.get('digest') for m in self.tags()}

    def chat(self, model, messages, options, think):
        body = {'model': model, 'messages': messages, 'stream': False, 'options': options}
        if think is not None:
            body['think'] = think
        return self._post('/api/chat', body)


class ApiError(RuntimeError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class ApiClient:
    """Minimal client for an OpenAI-compatible /chat/completions endpoint, such as Alibaba Cloud
    Model Studio, using only the standard library. The key is sent only in the Authorization
    header and is never written to the results. Replies are returned in Ollama's shape, so the
    rest of the runner treats both backends alike."""

    RETRY_CODES = {429, 500, 502, 503, 504}

    def __init__(self, base, key, timeout=600, retry_delays=(5, 15, 30, 60, 120)):
        self.base = base.rstrip('/')
        self._key = key
        self.timeout = timeout
        self.retry_delays = retry_delays

    def _request(self, path, body=None):
        data = None if body is None else json.dumps(body).encode('utf-8')
        headers = {'Authorization': f'Bearer {self._key}'}
        if data is not None:
            headers['Content-Type'] = 'application/json'
        for attempt in range(len(self.retry_delays) + 1):
            last = attempt == len(self.retry_delays)
            req = urllib.request.Request(self.base + path, data=data, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    return json.loads(r.read().decode('utf-8'))
            except urllib.error.HTTPError as e:
                detail = e.read().decode('utf-8', 'replace')[:500]
                if e.code in self.RETRY_CODES and not last:
                    time.sleep(self._wait(e, attempt))
                    continue
                raise ApiError(e.code, f'API returned HTTP {e.code}: {detail}') from None
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                if not last:
                    time.sleep(self.retry_delays[attempt])
                    continue
                raise RuntimeError(f'cannot reach {self.base}: {e}') from None

    def _wait(self, error, attempt):
        after = (error.headers or {}).get('Retry-After', '')
        if after.isdigit():
            return min(int(after), 300)
        return self.retry_delays[attempt]

    def list_models(self):
        """Model ids the endpoint offers, or None if it does not list them."""
        try:
            reply = self._request('/models')
        except ApiError as e:
            if e.code in (401, 403):
                raise
            return None
        return {m['id']: None for m in reply.get('data', []) if m.get('id')}

    def chat(self, model, messages, options, think):
        body = {'model': model, 'messages': messages, 'stream': False,
                'temperature': options['temperature'], 'seed': options['seed'],
                'max_tokens': options['num_predict']}
        if think is not None:
            body['enable_thinking'] = think  # Qwen models on Model Studio; dropped if the endpoint rejects it
        reply = self._request('/chat/completions', body)
        choice = (reply.get('choices') or [{}])[0]
        msg = choice.get('message') or {}
        usage = reply.get('usage') or {}
        return {'message': {'content': msg.get('content') or '', 'thinking': msg.get('reasoning_content')},
                'eval_count': usage.get('completion_tokens'), 'prompt_eval_count': usage.get('prompt_tokens'),
                'done_reason': choice.get('finish_reason'),
                'served_model': reply.get('model'), 'system_fingerprint': reply.get('system_fingerprint')}


def make_client(args):
    if args.backend == 'ollama':
        return Ollama(args.host, args.timeout)
    key = os.environ.get(args.api_key_env, '').strip()
    if not key:
        raise SystemExit(f'Put the API key in the environment variable {args.api_key_env} first. '
                         f'In PowerShell: $env:{args.api_key_env} = Read-Host "API key"')
    return ApiClient(args.api_base, key, args.timeout)


def safe_name(model, think):
    base = re.sub(r'[^A-Za-z0-9._-]+', '_', model)
    return base + ('__think' if think else '')


def is_truncated(r):
    """The reply hit the token limit before giving a final answer."""
    return r.get('done_reason') == 'length' and parse_answer(r.get('content', '')) is None


def done_keys(path, retry_truncated=False):
    keys = set()
    if path.exists():
        for line in path.read_text(encoding='utf-8').splitlines():
            if line.strip():
                r = json.loads(line)
                key = (r['item_id'], r['condition'], r['sample'])
                if r.get('error') or (retry_truncated and is_truncated(r)):
                    keys.discard(key)  # a later successful record for the same key re-adds it
                else:
                    keys.add(key)
    return keys


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--models', nargs='+', default=[],
                   help='model names, separated by spaces or commas')
    p.add_argument('--backend', choices=('ollama', 'api'), default='ollama',
                   help='ollama: local models (default); api: an OpenAI-compatible API')
    p.add_argument('--api-base', default=DEFAULT_API_BASE,
                   help='API base URL; the default is Alibaba Cloud Model Studio (international). '
                        'Use the base URL for the region your key belongs to.')
    p.add_argument('--api-key-env', default=DEFAULT_API_KEY_ENV,
                   help='environment variable that holds the API key (default DASHSCOPE_API_KEY)')
    p.add_argument('--list-models', action='store_true', help='print the available model names and exit')
    p.add_argument('--conditions', default=','.join(CONDITIONS), help='default: C0,C1,C2,C3')
    p.add_argument('--items', type=Path, default=ITEMS)
    p.add_argument('--out', type=Path, default=RESULTS / 'raw')
    p.add_argument('--samples', type=int, default=1,
                   help='answers per item and condition; 1 = greedy (temperature 0), more = temperature 0.7')
    p.add_argument('--think', choices=('off', 'on'), default='off',
                   help="reasoning mode for models that support it (default off: direct answers)")
    p.add_argument('--num-predict', type=int, default=None,
                   help='max tokens per reply (default 1024 for Ollama, 4096 for an API, 8192 with --think on)')
    p.add_argument('--num-ctx', type=int, default=4096)
    p.add_argument('--host', default=DEFAULT_HOST)
    p.add_argument('--timeout', type=int, default=600, help='seconds per call')
    p.add_argument('--limit', type=int, default=None, help='only the first N items (for a smoke test)')
    p.add_argument('--retry-truncated', action='store_true',
                   help='re-run only calls whose reply hit the token limit before a final answer '
                        '(use with a larger --num-predict)')
    p.add_argument('--dry-run', action='store_true', help='print the prompts for one item and exit')
    return p.parse_args(argv)


def run(args, client=None, log=print):
    items = load_items(args.items)
    if args.limit:
        items = items[:args.limit]
    conditions = [c.strip() for c in args.conditions.split(',') if c.strip()]
    bad = [c for c in conditions if c not in CONDITIONS]
    if bad:
        raise SystemExit(f'unknown condition(s): {bad}')
    models = [m.strip() for arg in args.models for m in arg.split(',') if m.strip()]
    think = args.think == 'on'
    api = args.backend == 'api'
    if api and think:
        raise SystemExit('--think on is supported only with --backend ollama.')
    if not models and not args.list_models and not args.dry_run:
        raise SystemExit('Name at least one model with --models (or use --list-models).')
    num_predict = args.num_predict or (8192 if think else 4096 if api else 1024)

    if args.dry_run:
        for c in conditions:
            log(f'===== {c} =====')
            for m in build_messages(items[0], c):
                log(f"[{m['role']}]\n{m['content']}\n")
        return []

    client = client or make_client(args)
    if api:
        try:
            offered = client.list_models()
        except ApiError as e:
            raise SystemExit(f'The API rejected the key ({e}). Check the key, and that --api-base '
                             'is the base URL for the region the key belongs to.')
        except Exception as e:  # noqa: BLE001 - report any connection problem plainly
            raise SystemExit(f'Cannot reach the API at {args.api_base} ({e}).')
        if args.list_models:
            log('\n'.join(sorted(offered)) if offered else
                'This API does not list its models. See the model list in its console.')
            return []
        if offered is None:
            log('Note: the API does not list its models, so the names were not checked.')
        else:
            missing = [m for m in models if m not in offered]
            if missing:
                raise SystemExit(f'Model(s) not offered by the API: {missing}. '
                                 'Run with --list-models to see the names.')
        installed = {}
    else:
        try:
            installed = client.list_models()
        except Exception as e:  # noqa: BLE001 - report any connection problem plainly
            raise SystemExit(f'Cannot reach Ollama at {args.host} ({e}). Is Ollama running?')
        if args.list_models:
            log('\n'.join(sorted(installed)))
            return []
        missing = [m for m in models if m not in installed]
        if missing:
            raise SystemExit(f'Model(s) not installed in Ollama: {missing}. Run: ollama pull <name>')

    args.out.mkdir(parents=True, exist_ok=True)
    items_sha = file_sha256(args.items)
    written = []
    for model in models:
        path = args.out / f'{safe_name(model, think)}.jsonl'
        done = done_keys(path, args.retry_truncated)
        jobs = [(s, c, it) for s in range(args.samples) for c in conditions for it in items
                if (it['item_id'], c, s) not in done]
        log(f'{model} (thinking {args.think}): {len(jobs)} calls to make, {len(done)} already done -> {path}')
        # Ask for direct answers explicitly. Some models or endpoints reject the field; it is
        # then omitted for the rest of the run.
        send_think = think
        with path.open('a', encoding='utf-8') as out:
            for n, (sample, condition, item) in enumerate(jobs, 1):
                messages = build_messages(item, condition)
                options = {'temperature': 0 if args.samples == 1 else 0.7, 'seed': sample,
                           'num_predict': num_predict}
                if not api:
                    options['num_ctx'] = args.num_ctx
                record = {
                    'model': model, 'backend': args.backend, 'model_digest': installed.get(model),
                    'think': args.think,
                    'item_id': item['item_id'], 'theorem_id': item['theorem_id'], 'variant': item['variant'],
                    'condition': condition, 'sample': sample, 'gold': item['gold'],
                    'options': options, 'messages_sha256': messages_sha256(messages),
                    'items_sha256': items_sha,
                    'time_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
                    'retry_of_truncated': bool(args.retry_truncated),
                }
                if api:
                    record['api_base'] = args.api_base
                t0 = time.time()
                try:
                    try:
                        reply = client.chat(model, messages, options, send_think)
                    except RuntimeError as e:
                        if send_think is not None and 'think' in str(e).lower():
                            send_think = None
                            reply = client.chat(model, messages, options, None)
                        else:
                            raise
                    msg = reply.get('message', {})
                    record.update(
                        content=msg.get('content', ''), thinking=msg.get('thinking'),
                        answer=parse_answer(msg.get('content', '')),
                        eval_count=reply.get('eval_count'), prompt_eval_count=reply.get('prompt_eval_count'),
                        done_reason=reply.get('done_reason'), seconds=round(time.time() - t0, 2),
                        think_sent=send_think)
                    if api:
                        record.update(served_model=reply.get('served_model'),
                                      system_fingerprint=reply.get('system_fingerprint'))
                except Exception as e:  # noqa: BLE001 - keep going; failed calls are retried next run
                    record.update(error=str(e), seconds=round(time.time() - t0, 2))
                out.write(json.dumps(record, ensure_ascii=False) + '\n')
                out.flush()
                written.append(record)
                status = record.get('error') or (record['answer'] or 'UNPARSED')
                log(f"  [{n}/{len(jobs)}] {item['item_id']:<18} {condition}  gold {item['gold']:<7} -> {status}  ({record['seconds']}s)")
    return written


def main(argv=None):
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    records = run(parse_args(argv))
    errors = sum(1 for r in records if r.get('error'))
    if errors:
        print(f'\n{errors} call(s) failed and were not counted. Rerun the same command to retry them.')
    print('\nDone. Next: python -m pilot.score')


if __name__ == '__main__':
    main()
