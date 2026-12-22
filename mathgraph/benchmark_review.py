"""Check draft benchmark integrity and review coverage, without generating labels or rankings."""
import argparse
import csv
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path
from .corpus_review import validate_batch5


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def read_csv(p):
    with p.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def inspect(folder=Path('archive/benchmark_draft')):
    _, records, graph = validate_batch5()
    manifest = json.loads((folder/'manifest.json').read_text(encoding='utf8'))
    if manifest['status'] != 'draft_not_independent' or manifest['ranking_executed'] is not False:
        raise ValueError('unexpected draft status')
    if digest(Path('archive/data_expanded_batch5/manifest.json')) != manifest['corpus_manifest_sha256']:
        raise ValueError('corpus fingerprint mismatch')
    if digest(folder/'queries.jsonl') != manifest['query_sha256']:
        raise ValueError('query fingerprint mismatch')
    queries = [json.loads(l) for l in (folder/'queries.jsonl').read_text(encoding='utf8').splitlines()]
    if any(set(q) != {'query_id','pair_id','domain','text'} or not q['text'].strip() for q in queries):
        raise ValueError('query fields invalid')
    qids = {q['query_id'] for q in queries}
    pairs = Counter(q['pair_id'] for q in queries)
    if len(queries) != manifest['query_count'] or len(qids) != len(queries) or len({q['text'] for q in queries}) != len(queries) or len(pairs) != manifest['pair_count'] or set(pairs.values()) != {2}:
        raise ValueError('query counts or pairs invalid')
    if any(len({q['domain'] for q in queries if q['pair_id']==p}) != 1 for p in pairs):
        raise ValueError('pair domains disagree')
    ids = {r['statement_id'] for r in records}
    tables = [('record_review.csv',('statement_id',),{(i,) for i in ids},('reviewer','verdict','evidence_locator','rationale')),
              ('edge_review.csv',('edge_id',),{(i,) for i in graph.edges},('reviewer','verdict','evidence_locator','correction')),
              ('query_review.csv',('query_id',),{(i,) for i in qids},('reviewer','verdict','goal_description','answerability','full_corpus_reviewed','rationale')),
              ('judgments_template.csv',('query_id','statement_id'),{(q,s) for q in qids for s in ids},('reviewer','relevance','applicability','evidence_locator','rationale'))]
    coverage={}
    for fname, keys, expected, fields in tables:
        rows = read_csv(folder/fname)
        observed = {tuple(r[k] for k in keys) for r in rows}
        if len(rows) != len(expected) or observed != expected:
            raise ValueError(f'{fname}: missing or duplicate keys')
        if fname=='query_review.csv' and {r['query_id']:r['text'] for r in rows}!={q['query_id']:q['text'] for q in queries}:
            raise ValueError('query worksheet text mismatch')
        coverage[fname] = {'slots':len(rows),'rows_with_required_fields':sum(all(r[f].strip() for f in fields) for r in rows)}
    if coverage['judgments_template.csv']['slots'] != manifest['judgment_slots']:
        raise ValueError('judgment slot count mismatch')
    return {'status':'draft_not_independent','queries':len(queries),'pairs':len(pairs),'domains':dict(Counter(q['domain'] for q in queries)), 'review_coverage':coverage,'ranking_executed':False,'note':'Field coverage is not validation of judgments. Independent review and adjudication required.'}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--folder',type=Path,default=Path('archive/benchmark_draft'))
    p.add_argument('--out',type=Path)
    args=p.parse_args()
    result=json.dumps(inspect(args.folder),indent=2)+'\n'
    if args.out: args.out.write_text(result,encoding='utf8')
    else: print(result,end='')

if __name__=='__main__': main()
