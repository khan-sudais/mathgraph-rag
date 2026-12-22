"""Offline, separate human-judgment workflow for frozen v0.9.8 outputs.
Never used by the ranker. Pooled nDCG is not full-corpus recall.
"""
import argparse
from collections import defaultdict
import csv
import json
import math
from pathlib import Path
from .checker import ValidationError
from .review_v097 import load_revision
from .experiment_v098 import digest, ROOT, write_json

GRADES={'0','1','2'}
SCOPES={'met','missing','contradicted','not_assessable'}
FIELDS=('run_sha256','query_id','statement_id','query_text','title','statement','conclusion','scope_limit','required_conditions','direct_grade','support_grade','human_scope','reviewer_id','notes')

def validate_run(path,graph):
    run=json.loads(Path(path).read_text(encoding='utf8'))
    if run.get('status')!='development_only_unjudged':raise ValidationError('expected frozen unjudged run')
    if run.get('input_sha256',{}).get('revision_manifest')!=digest(ROOT/'archive'/'data_revision_v097'/'manifest.json'):
        raise ValidationError('run corpus identity mismatch')
    qs={q['query_id']:q['text'] for q in run['queries']}
    if len(qs)!=len(run['queries']):raise ValidationError('duplicate query')
    pool=set();keys=set()
    for r in run['rows']:
        q=r['query_id'];key=(q,r['method'],r['variant'],r['budget_per_lane'],r['k_per_lane'])
        if q not in qs or key in keys:raise ValidationError('invalid/duplicate run row')
        keys.add(key)
        B,k=r['budget_per_lane'],r['k_per_lane']
        if not 0<k<=B:raise ValidationError('invalid budget')
        for lane in ('direct','support'):
            checked=r[lane+'_checked'];ids=r[lane+'_ids']
            if len(checked)>B or len(ids)>k or ids!=[h['statement_id'] for h in checked[:k]] or len(set(ids))!=len(ids):
                raise ValidationError('rank/cap mismatch')
            if any(s not in graph.records for s in ids):raise ValidationError('unknown statement ID')
            pool.update((q,s) for s in ids)
    if not pool:raise ValidationError('empty judgment pool')
    return run,qs,pool

def create_template(run_path,output,graph):
    run,qs,pool=validate_run(run_path,graph);h=digest(run_path)
    # Sorted pair identity, never reveal system variant or rank.
    with Path(output).open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=FIELDS);w.writeheader()
        for q,s in sorted(pool):
            r=graph.records[s]
            w.writerow(dict(run_sha256=h,query_id=q,statement_id=s,query_text=qs[q],title=r['title'],statement=r['statement'],conclusion=r['conclusion'],scope_limit=r.get('scope_limit',''),required_conditions=json.dumps(r['required_all'],ensure_ascii=False)))
    return len(pool)

def read_judgments(path,expected,run_hash,qs,records):
    labeled={};reviewers=set()
    with Path(path).open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        if tuple(reader.fieldnames or ())!=FIELDS:raise ValidationError('judgment columns do not match template')
        for j in reader:
            key=(j['query_id'],j['statement_id'])
            if key not in expected or key in labeled or j['run_sha256']!=run_hash:raise ValidationError('wrong/duplicate judgment identity')
            q,s=key;r=records[s]
            if j['query_text']!=qs[q] or j['title']!=r['title'] or j['statement']!=r['statement'] or j['conclusion']!=r['conclusion'] or j['scope_limit']!=r.get('scope_limit','') or j['required_conditions']!=json.dumps(r['required_all'],ensure_ascii=False):
                raise ValidationError('judgment template content changed')
            if j['direct_grade'] not in GRADES or j['support_grade'] not in GRADES or j['human_scope'] not in SCOPES or not j['reviewer_id'].strip():
                raise ValidationError(f'unjudged or invalid row {key}; no automatic labels')
            reviewers.add(j['reviewer_id'].strip())
            labeled[key]=(int(j['direct_grade']),int(j['support_grade']),j['human_scope'])
    if labeled.keys()!=expected:raise ValidationError('incomplete judgment pool')
    return labeled,sorted(reviewers)

def dcg(grades):
    return sum((2**g-1)/math.log2(i+2) for i,g in enumerate(grades))

def score(run_path,judgment_path,graph):
    run,qs,pool=validate_run(run_path,graph)
    labels,reviewers=read_judgments(judgment_path,pool,digest(run_path),qs,graph.records)
    per_q=defaultdict(list)
    for (q,_),value in labels.items():per_q[q].append(value)
    groups=defaultdict(list)
    for r in run['rows']:
        q=r['query_id'];k=r['k_per_lane'];row={}
        for i,lane in enumerate(('direct','support')):
            ids=r[lane+'_ids'];obs=[labels[q,s][i] for s in ids]
            ideal=dcg(sorted((x[i] for x in per_q[q]),reverse=True)[:k])
            row[lane+'_pooled_ndcg']=dcg(obs)/ideal if ideal else None
            row[lane+'_precision_at_k']=sum(g>0 for g in obs)/k
            row[lane+'_relevant_scope_met_at_k']=sum(labels[q,s][i]>0 and labels[q,s][2]=='met' for s in ids)/k
        # Scope agreement among unique returned candidates with assessable human scope.
        predicted={}
        for lane in ('direct','support'):
            for h in r[lane+'_checked'][:k]:predicted[h['statement_id']]=h['scope']['status']
        mapping={'met':'supported','missing':'unknown','contradicted':'guarantee_not_met'}
        known=[(s,v) for s,v in predicted.items() if labels[q,s][2] in mapping]
        row['scope_agreement']=sum(v==mapping[labels[q,s][2]] for s,v in known)/len(known) if known else None
        row['query_id']=q
        groups[r['method'],r['variant'],r['budget_per_lane'],k].append(row)
    return {'status':'human_supplied_pooled_development_judgments','run_sha256':digest(run_path),'judgments_sha256':digest(judgment_path),'judged_pairs':len(labels),'reviewer_ids':reviewers,
          'warning':'Reviewer identity and independence are not verified. Pooled nDCG is relative to judged pool, not complete corpus. Not confirmatory; queries are developer-authored. Scope agreement is descriptive, not a correctness proof.',
          'groups':[dict(method=m,variant=v,B=B,k=k,queries=len(rows),metrics={metric:{'mean':sum(vs)/len(vs) if vs else None,'eligible_queries':len(vs)} for metric in rows[0] if metric!='query_id' for vs in [[r[metric] for r in rows if r[metric] is not None]]},per_query=rows) for (m,v,B,k),rows in sorted(groups.items())]}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--run',type=Path,required=True)
    m=p.add_mutually_exclusive_group(required=True);m.add_argument('--template',type=Path);m.add_argument('--judgments',type=Path)
    p.add_argument('--out',type=Path);a=p.parse_args()
    try:
        _,_,graph=load_revision()
        if a.template:
            print(f'{create_template(a.run,a.template,graph)} blinded query/record pairs; all judgments blank')
        else:
            if not a.out:raise ValidationError('--out required for scored output')
            write_json(a.out,score(a.run,a.judgments,graph));print('wrote descriptive pooled judgment metrics')
    except (OSError,ValueError,KeyError,TypeError) as e:p.exit(2,f'error: {e}\n')

if __name__=='__main__':main()
