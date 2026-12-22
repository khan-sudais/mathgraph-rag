"""Score the pilot replies saved by pilot.run.

Run:  python -m pilot.score

Writes, in pilot/results/:
  summary.md    tables for the README and the write-up
  summary.json  every number in summary.md
  labels.csv    one row per reply for hand-checking. Fill manual_answer (YES/NO/DEPENDS) or
                manual_hypothesis (1/0) to override the automatic parse, then run score again.
                Filled columns are kept when the file is rewritten.

Measures (each reported separately, never merged):
  misapplied        fails items answered YES: the theorem's conclusion asserted where it is false
  correct rejection fails items answered NO
  correct use       holds items answered YES
  it depends        unspecified items answered DEPENDS
  names hypothesis  fails/unspecified items not answered YES whose reply mentions the deciding
                    hypothesis (keyword match, correctable in labels.csv)
95% intervals come from a bootstrap over theorems; paired comparisons between conditions use an
exact McNemar test on the same items.
"""
import argparse
import csv
import json
import math
import random
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from .common import (ANSWERS, CONDITION_NAMES, CONDITIONS, ITEMS, RESULTS, file_sha256, load_items,
                     names_hypothesis, parse_answer, visible_text)

LABEL_FIELDS = ['key', 'model', 'think', 'item_id', 'condition', 'sample', 'gold', 'auto_answer',
                'auto_hypothesis', 'manual_answer', 'manual_hypothesis', 'notes', 'reply_end']
TRUE_WORDS = {'1', 'y', 'yes', 'true'}
FALSE_WORDS = {'0', 'n', 'no', 'false'}

MEASURES = [
    # name, variant, predicate on the answer
    ('misapplied', 'fails', lambda a: a == 'YES'),
    ('correct_rejection', 'fails', lambda a: a == 'NO'),
    ('correct_use', 'holds', lambda a: a == 'YES'),
    ('it_depends', 'unspecified', lambda a: a == 'DEPENDS'),
]
MEASURE_TITLES = {
    'misapplied': 'Misapplied (fails → YES)',
    'correct_rejection': 'Correct rejection (fails → NO)',
    'correct_use': 'Correct use (holds → YES)',
    'it_depends': '"It depends" (unspecified → DEPENDS)',
    'accuracy': 'Overall accuracy',
    'names_hypothesis': 'Names the hypothesis',
}
COMPARISONS = [('C1', 'C0'), ('C2', 'C1'), ('C3', 'C1')]


def record_key(r):
    return f"{r['model']}|{r['think']}|{r['item_id']}|{r['condition']}|{r['sample']}"


def group_name(model, think):
    return model if think == 'off' else f'{model} (thinking)'


def load_records(raw_dir):
    latest = {}
    for path in sorted(Path(raw_dir).glob('*.jsonl')):
        for line in path.read_text(encoding='utf-8').splitlines():
            if line.strip():
                r = json.loads(line)
                if not r.get('error'):
                    latest[record_key(r)] = r
    return list(latest.values())


def read_labels(path):
    if not path.exists():
        return {}
    with path.open(encoding='utf-8-sig', newline='') as f:
        return {row['key']: row for row in csv.DictReader(f)}


def write_labels(path, records, labels, items):
    rows = []
    for r in sorted(records, key=lambda r: (r['model'], r['think'], r['condition'], r['item_id'], r['sample'])):
        key = record_key(r)
        old = labels.get(key, {})
        tail = visible_text(r.get('content', '')).strip()[-500:].replace('\r', '').replace('\n', ' ⏎ ')
        rows.append({
            'key': key, 'model': r['model'], 'think': r['think'], 'item_id': r['item_id'],
            'condition': r['condition'], 'sample': r['sample'], 'gold': r['gold'],
            'auto_answer': auto_answer(r) or ('TRUNCATED' if r.get('done_reason') == 'length' else 'UNPARSED'),
            'auto_hypothesis': int(names_hypothesis(r.get('content', ''), items[r['item_id']]['keywords'])),
            'manual_answer': old.get('manual_answer', ''), 'manual_hypothesis': old.get('manual_hypothesis', ''),
            'notes': old.get('notes', ''), 'reply_end': tail,
        })
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=LABEL_FIELDS)
        w.writeheader()
        w.writerows(rows)


def auto_answer(r):
    """Re-parse the saved reply, so parser fixes apply to old runs too."""
    return parse_answer(r.get('content', ''))


def final_answer(r, label):
    manual = (label or {}).get('manual_answer', '').strip().upper()
    if manual in ANSWERS:
        return manual, True
    return auto_answer(r), False


def final_hypothesis(r, label, item):
    manual = (label or {}).get('manual_hypothesis', '').strip().lower()
    if manual in TRUE_WORDS:
        return True
    if manual in FALSE_WORDS:
        return False
    return names_hypothesis(r.get('content', ''), item['keywords'])


def mcnemar_exact(pairs):
    """pairs: list of (a, b) booleans for the same items under two conditions."""
    b = sum(1 for x, y in pairs if x and not y)
    c = sum(1 for x, y in pairs if y and not x)
    n = b + c
    if n == 0:
        return b, c, 1.0
    tail = sum(math.comb(n, k) for k in range(min(b, c) + 1)) / 2 ** n
    return b, c, min(1.0, 2 * tail)


def bootstrap_ci(values_by_theorem, reps=2000, seed=12345):
    """values_by_theorem: {theorem_id: [values]}; resample theorems with replacement."""
    keys = sorted(values_by_theorem)
    if not keys:
        return None, None
    rng = random.Random(seed)
    stats = []
    for _ in range(reps):
        vals = [v for k in (rng.choice(keys) for _ in keys) for v in values_by_theorem[k]]
        stats.append(sum(vals) / len(vals))
    stats.sort()
    return stats[int(0.025 * reps)], stats[int(0.975 * reps) - 1]


def summarize(records, items, labels):
    # outcome[group][condition][item_id] -> list over samples of (answer, named)
    outcome = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    hand_checked = 0
    for r in records:
        label = labels.get(record_key(r))
        answer, manual = final_answer(r, label)
        hand_checked += manual
        named = final_hypothesis(r, label, items[r['item_id']])
        outcome[group_name(r['model'], r['think'])][r['condition']][r['item_id']].append((answer, named))

    def item_mean(samples, fn):
        return sum(1 for s in samples if fn(*s)) / len(samples)

    groups = {}
    for group, by_cond in sorted(outcome.items()):
        g = {'conditions': {}, 'comparisons': [], 'per_item': {}}
        for cond in CONDITIONS:
            if cond not in by_cond:
                continue
            res = by_cond[cond]
            row = {'n_items': len(res), 'unparsed': sum(1 for s in res.values() for a, _ in s if a is None)}
            for name, variant, pred in MEASURES:
                vals = defaultdict(list)
                for iid, samples in res.items():
                    if items[iid]['variant'] == variant:
                        vals[items[iid]['theorem_id']].append(item_mean(samples, lambda a, n: pred(a)))
                row[name] = rate_entry(vals)
            acc = defaultdict(list)
            hyp = defaultdict(list)
            for iid, samples in res.items():
                it = items[iid]
                acc[it['theorem_id']].append(item_mean(samples, lambda a, n: a == it['gold']))
                if it['variant'] != 'holds':
                    hyp[it['theorem_id']].append(item_mean(samples, lambda a, n: a != 'YES' and n))
            row['accuracy'] = rate_entry(acc)
            row['names_hypothesis'] = rate_entry(hyp)
            g['conditions'][cond] = row
            g['per_item'][cond] = {iid: [a for a, _ in s] for iid, s in res.items()}
        for name, variant, pred in MEASURES:
            if name == 'correct_rejection':
                continue  # mirrors 'misapplied' closely; kept in the main table only
            for new, base in COMPARISONS:
                if new not in by_cond or base not in by_cond:
                    continue
                pairs = []
                for iid, samples in by_cond[new].items():
                    if items[iid]['variant'] == variant and iid in by_cond[base]:
                        a = item_mean(samples, lambda x, n: pred(x)) >= 0.5
                        b = item_mean(by_cond[base][iid], lambda x, n: pred(x)) >= 0.5
                        pairs.append((a, b))
                up, down, p = mcnemar_exact(pairs)
                g['comparisons'].append({'measure': name, 'new': new, 'base': base, 'n_pairs': len(pairs),
                                         'base_rate': g['conditions'][base][name]['rate'],
                                         'new_rate': g['conditions'][new][name]['rate'],
                                         'items_up': up, 'items_down': down, 'p_exact_mcnemar': p})
        groups[group] = g
    return groups, hand_checked


def rate_entry(values_by_theorem):
    vals = [v for vs in values_by_theorem.values() for v in vs]
    if not vals:
        return {'k': 0, 'n': 0, 'rate': None, 'ci95': [None, None]}
    lo, hi = bootstrap_ci(values_by_theorem)
    return {'k': round(sum(vals), 3), 'n': len(vals), 'rate': sum(vals) / len(vals), 'ci95': [lo, hi]}


def fmt_rate(e):
    if e['rate'] is None:
        return '–'
    k = int(e['k']) if float(e['k']).is_integer() else e['k']
    lo, hi = e['ci95']
    return f"{k}/{e['n']} ({e['rate']:.0%}) [{lo:.0%}–{hi:.0%}]"


def fmt_p(p):
    if p < 0.001:
        return '<0.001'
    return '1' if p >= 0.9995 else f'{p:.3f}'


def render_markdown(groups, items, meta):
    out = ['# Pilot results', '',
           f"Generated {meta['generated_utc']} from {meta['n_records']} replies "
           f"({meta['hand_checked']} answers hand-checked). Items file SHA-256 `{meta['items_sha256'][:12]}…`.", '',
           f"Replies re-run after hitting the token limit: {meta['retried_after_truncation']}. "
           f"Replies still cut off before a final answer (counted as wrong): {meta['truncated_without_answer']}.", '',
           'Each cell: count / items (rate) [95% bootstrap interval over theorems].', '']
    for group, g in groups.items():
        out += [f'## {group}', '',
                '| Condition | ' + ' | '.join(MEASURE_TITLES[m] for m in MEASURE_TITLES) + ' | Unparsed |',
                '|---|' + '---:|' * (len(MEASURE_TITLES) + 1)]
        for cond, row in g['conditions'].items():
            out.append(f"| {cond}: {CONDITION_NAMES[cond]} | " +
                       ' | '.join(fmt_rate(row[m]) for m in MEASURE_TITLES) + f" | {row['unparsed']} |")
        out += ['', '**Paired comparisons** (exact McNemar test on the same items):', '',
                '| Measure | Comparison | Rate | Items up / down | p |', '|---|---|---|---:|---:|']
        for c in g['comparisons']:
            rate = '–' if c['base_rate'] is None else f"{c['base_rate']:.0%} → {c['new_rate']:.0%}"
            out.append(f"| {MEASURE_TITLES[c['measure']]} | {c['new']} vs {c['base']} | {rate} | "
                       f"{c['items_up']} / {c['items_down']} | {fmt_p(c['p_exact_mcnemar'])} |")
        out.append('')
    out += per_theorem_table(groups, items, 'fails', 'Answers on the *fails* items (correct answer NO)')
    out += per_theorem_table(groups, items, 'unspecified', 'Answers on the *unspecified* items (correct answer DEPENDS)')
    return '\n'.join(out) + '\n'


def per_theorem_table(groups, items, variant, title):
    short = {'YES': 'Y', 'NO': 'N', 'DEPENDS': 'D', None: '?'}
    theorems = []
    for it in items.values():
        if it['variant'] == variant:
            theorems.append(it)
    cols = [(g, c) for g, data in groups.items() for c in data['per_item']]
    if not cols:
        return []
    lines = [f'## {title}', '', 'Y = yes, N = no, D = depends, ? = unparsed; with several samples, the majority answer.', '',
             '| Theorem | Varied hypothesis | ' + ' | '.join(f'{g} {c}' for g, c in cols) + ' |',
             '|---|---|' + '---|' * len(cols)]
    for it in theorems:
        cells = []
        for g, c in cols:
            answers = groups[g]['per_item'][c].get(it['item_id'])
            if not answers:
                cells.append('')
                continue
            top = max(set(answers), key=answers.count)
            mark = short[top] + ('' if top == it['gold'] else ' ✗')
            cells.append(mark)
        lines.append(f"| {it['theorem_name']} | {it['target_hypothesis']} | " + ' | '.join(cells) + ' |')
    return lines + ['']


def main(argv=None):
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--raw', type=Path, default=RESULTS / 'raw')
    p.add_argument('--out', type=Path, default=RESULTS)
    p.add_argument('--items', type=Path, default=ITEMS)
    p.add_argument('--quiet', action='store_true', help='do not print the tables')
    a = p.parse_args(argv)

    items = {it['item_id']: it for it in load_items(a.items)}
    records = [r for r in load_records(a.raw) if r['item_id'] in items]
    if not records:
        raise SystemExit(f'No replies found in {a.raw}. Run python -m pilot.run first.')
    labels_path = a.out / 'labels.csv'
    labels = read_labels(labels_path)
    groups, hand_checked = summarize(records, items, labels)
    meta = {'generated_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
            'n_records': len(records), 'hand_checked': hand_checked,
            'truncated_without_answer': sum(1 for r in records if r.get('done_reason') == 'length' and auto_answer(r) is None),
            'retried_after_truncation': sum(1 for r in records if r.get('retry_of_truncated')),
            'items_sha256': file_sha256(a.items)}
    write_labels(labels_path, records, labels, items)
    # newline='\n' keeps the files byte-identical on Windows and Linux.
    with (a.out / 'summary.json').open('w', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps({'meta': meta, 'groups': groups}, ensure_ascii=False, indent=2))
    md = render_markdown(groups, items, meta)
    with (a.out / 'summary.md').open('w', encoding='utf-8', newline='\n') as f:
        f.write(md)
    if not a.quiet:
        print(md)
    print(f"Wrote {a.out / 'summary.md'}, summary.json and labels.csv")


if __name__ == '__main__':
    main()
