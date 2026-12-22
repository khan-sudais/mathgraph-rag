"""Separate blind review of explicitly expressed predicates, not theorem relevance."""
import argparse
import csv
import json
from pathlib import Path
from .review_v097 import load_revision
from .checker import ValidationError
from .experiment_v098 import digest, write_json
from .judge_v098 import validate_run

FIELDS=('run_sha256','query_id','query_text','assessment','explicit_facts_json','reviewer_id','notes')

def create_template(run_path,output,graph):
    _,qs,_=validate_run(run_path,graph);h=digest(run_path)
    with Path(output).open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=FIELDS);w.writeheader()
        for q,text in sorted(qs.items()):w.writerow(dict(run_sha256=h,query_id=q,query_text=text))
    return len(qs)

def evaluate(run_path,judgments,ontology,graph):
    run,qs,_=validate_run(run_path,graph);h=digest(run_path);seen=set();rows=[]
    with Path(judgments).open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        if tuple(reader.fieldnames or ())!=FIELDS:raise ValidationError('fact judgment columns mismatch')
        for j in reader:
            q=j['query_id']
            if q not in qs or q in seen or j['run_sha256']!=h or j['query_text']!=qs[q] or not j['reviewer_id'].strip():
                raise ValidationError('wrong or unreviewed fact judgment')
            seen.add(q)
            if j['assessment']=='unassessable':
                if not j['notes'].strip() or j['explicit_facts_json'].strip():raise ValidationError('unassessable requires explanation and blank facts')
                continue
            if j['assessment']!='assessable':raise ValidationError('assessment must be assessable or unassessable')
            labels=json.loads(j['explicit_facts_json'])
            if not isinstance(labels,dict) or any(p not in ontology.predicates or type(v) is not bool for p,v in labels.items()):
                raise ValidationError('explicit facts must be known predicate Boolean pairs')
            # Contradictory/ambiguous text needs the unassessable path; do not silently resolve.
            ontology.closure(labels)
            row={'query_id':q,'reviewer_id':j['reviewer_id']}
            for name in ('facts','used_facts'):
                actual=set(run['proposals'][q][name].items());gold=set(labels.items())
                row[name]={'tp':len(actual&gold),'fp':len(actual-gold),'fn':len(gold-actual)}
            rows.append(row)
    if seen!=qs.keys():raise ValidationError('incomplete fact-review sheet')
    metrics={}
    for key in ('facts','used_facts'):
        totals={k:sum(r[key][k] for r in rows) for k in ('tp','fp','fn')}
        tp,fp,fn=(totals[k] for k in ('tp','fp','fn'))
        metrics[key]=dict(**totals,precision=tp/(tp+fp) if tp+fp else None,recall=tp/(tp+fn) if tp+fn else None)
    return {'status':'human_supplied_fact_review','run_sha256':h,'judgments_sha256':digest(judgments),'assessable_queries':len(rows),'unassessable_queries':len(qs)-len(rows),'metrics':metrics,'per_query':rows,'warning':'Explicit facts only, not closure-derived premises; human reviewer independence not verified; development data, no general NLP claim.'}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--run',type=Path,required=True)
    m=p.add_mutually_exclusive_group(required=True);m.add_argument('--template',type=Path);m.add_argument('--judgments',type=Path)
    p.add_argument('--out',type=Path);a=p.parse_args()
    try:
        _,ontology,graph=load_revision()
        if a.template:print(f'{create_template(a.run,a.template,graph)} blank query-level fact reviews')
        else:
            if not a.out:raise ValidationError('--out required')
            write_json(a.out,evaluate(a.run,a.judgments,ontology,graph))
    except (OSError,ValueError,KeyError,TypeError) as e:p.exit(2,f'error: {e}\n')
if __name__=='__main__':main()
