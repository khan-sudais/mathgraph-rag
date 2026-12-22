"""Provenance-aware pooled development evaluation, compatible with frozen v098 and v099.

No automatic ground truth. Preliminary labels are deliberately separate from
declared-human labels; reviewer identity and independence are not verified.
"""
import argparse
import csv
import json
import re
from pathlib import Path
from collections import defaultdict
from .checker import ValidationError
from . import experiment_v098 as ex98, experiment_v099 as ex99
from . import review_v097, review_v099
from .judge_v098 import FIELDS, read_judgments, dcg
from .fact_judge_v098 import FIELDS as FACT_FIELDS
from .experiment_v098 import digest, write_json

PRELIM_ID = re.compile(r'(?:^|[\W_])(?:prelim|preliminary|auto|model|synthetic|fixture|not[-_ ]?human)(?:$|[\W_])',re.I)

def provenance_check(reviewers,provenance,attest=False):
    if not reviewers:raise ValidationError('no reviewer IDs')
    marked=[bool(PRELIM_ID.search(r)) for r in reviewers]
    if provenance=='preliminary':
        if not all(marked):raise ValidationError('preliminary reviewer IDs must be explicitly marked PRELIM')
        return 'preliminary_development_diagnostic_not_ground_truth'
    if provenance=='human_declared':
        if any(marked):raise ValidationError('preliminary or synthetic reviewer IDs cannot be declared human')
        if not attest:raise ValidationError('human-declared evaluation requires --attest-human; identity and independence remain unverified')
        return 'declared_human_development_judgments_independence_unverified'
    raise ValidationError('explicit provenance is required')

def validate_run(path):
    run=json.loads(Path(path).read_text(encoding='utf8'))
    if run.get('status')!='development_only_unjudged':raise ValidationError('expected unjudged development run')
    rev=run.get('revision','v098')
    if rev=='v099': module,loader,manifest=ex99,review_v099.load_revision,review_v099.DATA/'manifest.json'
    elif rev=='v098':module,loader,manifest=ex98,review_v097.load_revision,review_v097.DATA/'manifest.json'
    else:raise ValidationError('unknown run revision')
    _,ont,graph=loader()
    ident=run.get('input_sha256',{})
    if ident.get('revision_manifest')!=digest(manifest) or ident.get('runner')!=digest(module.__file__):raise ValidationError('run revision or runner identity mismatch')
    qs={}
    for q in run['queries']:
        module.validate_input(q)
        if q['query_id'] in qs:raise ValidationError('duplicate query')
        qs[q['query_id']]=q['text']
    if ident.get('queries') is not None:
        if ident['queries']!=digest(module.DEV) or run['queries']!=module.load_jsonl(module.DEV,'query_id'):raise ValidationError('query identity mismatch')
    elif set(qs)!={'DEV98-CUSTOM'}:raise ValidationError('custom run must have exactly one custom query')
    methods=['bm25','tfidf','bm25_content']+(['semantic'] if run.get('embedding') is not None else [])
    vs=['global','task_route','seed_task','typed','flat_noncontrast']+[f'null_{s}' for s in module.NULL_SEEDS]
    if run['variants']!=vs or run['method_count']!=len(methods) or run['grid']!=[list(x) for x in module.GRID]:raise ValidationError('configuration mismatch')
    expected={(q,m,v,B,k) for q in qs for m in methods for v in vs for B,k in module.GRID}
    seen=set();pool=set()
    for r in run['rows']:
        q=r['query_id'];B,k=r['budget_per_lane'],r['k_per_lane'];key=q,r['method'],r['variant'],B,k
        if key not in expected or key in seen:raise ValidationError('invalid/duplicate configuration')
        seen.add(key);count=0;unique=set()
        for lane in ('direct','support'):
            h=r[lane+'_checked'];ids=r[lane+'_ids'];checked=[x['statement_id'] for x in h]
            if len(h)>B or ids!=checked[:k] or len(set(checked))!=len(checked) or not set(checked)<=graph.records.keys():raise ValidationError('invalid checked list/cap')
            if any(x['rank']!=i or x['scope']['statement_id']!=x['statement_id'] or x['scope']['status'] not in {'supported','unknown','guarantee_not_met'} for i,x in enumerate(h,1)):raise ValidationError('invalid scope/rank trace')
            pool.update((q,s) for s in ids);count+=len(h);unique.update(checked)
        if r['check_calls']!=count or r['unique_checked']!=len(unique):raise ValidationError('invalid check counts')
    if seen!=expected or not pool:raise ValidationError('incomplete run or empty pool')
    if set(run['proposals'])!=qs.keys():raise ValidationError('incomplete proposal set')
    return run,rev,qs,pool,ont,graph

def template(run_path,out,kind='pair'):
    _,_,qs,pool,_,graph=validate_run(run_path);h=digest(run_path)
    with Path(out).open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=FIELDS if kind=='pair' else FACT_FIELDS);w.writeheader()
        if kind=='pair':
            for q,s in sorted(pool):
                r=graph.records[s]
                w.writerow(dict(run_sha256=h,query_id=q,statement_id=s,query_text=qs[q],title=r['title'],statement=r['statement'],conclusion=r['conclusion'],scope_limit=r.get('scope_limit',''),required_conditions=json.dumps(r['required_all'],ensure_ascii=False)))
            return len(pool)
        for q,t in sorted(qs.items()):w.writerow(dict(run_sha256=h,query_id=q,query_text=t))
        return len(qs)

def lane_metrics(labels,observed,k,idx):
    # Relevance alone and scope-qualified relevance are independent reported outcomes.
    gold=[x[idx] for x in labels];joint=[x[idx] if x[2]=='met' else 0 for x in labels]
    obs=[x[idx] for x in observed];joint_obs=[x[idx] if x[2]=='met' else 0 for x in observed]
    ideal=dcg(sorted(gold,reverse=True)[:k]);joint_ideal=dcg(sorted(joint,reverse=True)[:k])
    return {'topic_pooled_ndcg':dcg(obs)/ideal if ideal else None,
            'scope_qualified_pooled_ndcg':dcg(joint_obs)/joint_ideal if joint_ideal else None,
            'topic_precision_at_k':sum(g>0 for g in obs)/k,
            'scope_qualified_precision_at_k':sum(g>0 for g in joint_obs)/k,
            'relevant_contradicted_at_k':sum(x[idx]>0 and x[2]=='contradicted' for x in observed)/k,
            'relevant_missing_at_k':sum(x[idx]>0 and x[2]=='missing' for x in observed)/k,
            'relevant_not_assessable_at_k':sum(x[idx]>0 and x[2]=='not_assessable' for x in observed)/k,
            'pool_contains_scope_qualified_relevant':int(any(g>0 for g in joint)),
            'pool_contains_scope_qualified_grade2':int(any(g==2 for g in joint)),
            'returned_scope_qualified_relevant':int(any(g>0 for g in joint_obs))}

def meta(run_path,labels_path,rev,reviewers,provenance,attest):
    return {'status':provenance_check(reviewers,provenance,attest),'revision':rev,'run_sha256':digest(run_path),
            'judgments_sha256':digest(labels_path),'reviewer_ids':reviewers,'provenance':provenance,
            'warning':'Pooled development diagnostics, not full-corpus recall or confirmatory evidence. Preliminary labels are not ground truth. Declared identities/independence are not verified. Scope-qualified gains rely on review labels, not system scope predictions. Zero eligible ideal is undefined, not zero performance. A no-positive pool does not establish corpus unanswerability.'}

def score_pairs(run_path,labels_path,provenance,attest=False):
    run,rev,qs,pool,_,graph=validate_run(run_path)
    labels,reviewers=read_judgments(labels_path,pool,digest(run_path),qs,graph.records)
    result=meta(run_path,labels_path,rev,reviewers,provenance,attest)
    per_q=defaultdict(list);groups=defaultdict(list)
    for (q,_),lab in labels.items():per_q[q].append(lab)
    for r in run['rows']:
        q=r['query_id'];k=r['k_per_lane'];row={'query_id':q}
        for i,lane in enumerate(('direct','support')):
            obs=[labels[q,s] for s in r[lane+'_ids']]
            row.update({lane+'_'+n:v for n,v in lane_metrics(per_q[q],obs,k,i).items()})
        groups[r['method'],r['variant'],r['budget_per_lane'],k].append(row)
    result['judged_pairs']=len(labels);result['queries']=len(qs)
    result['groups']=[dict(method=m,variant=v,B=B,k=k,queries=len(rows),metrics={metric:{'mean':sum(vs)/len(vs) if vs else None,'eligible_queries':len(vs)} for metric in rows[0] if metric!='query_id' for vs in [[r[metric] for r in rows if r[metric] is not None]]},per_query=rows) for (m,v,B,k),rows in sorted(groups.items())]
    return result

def score_facts(run_path,labels_path,provenance,attest=False):
    run,rev,qs,_,ont,_=validate_run(run_path)
    h=digest(run_path);seen=set();reviewers=set();rows=[]
    with Path(labels_path).open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        if tuple(reader.fieldnames or ())!=FACT_FIELDS:raise ValidationError('wrong fact columns')
        for j in reader:
            q=j['query_id'];reviewer=j['reviewer_id'].strip()
            if q not in qs or q in seen or j['run_sha256']!=h or j['query_text']!=qs[q] or not reviewer:raise ValidationError('invalid fact review identity')
            reviewers.add(reviewer);seen.add(q)
            if j['assessment']=='unassessable':
                if j['explicit_facts_json'].strip() or not j['notes'].strip():raise ValidationError('unassessable requires reason and blank facts')
                rows.append({'query_id':q,'assessment':'unassessable'});continue
            if j['assessment']!='assessable':raise ValidationError('invalid assessment')
            g=json.loads(j['explicit_facts_json'])
            if not isinstance(g,dict) or any(k not in ont.predicates or type(v) is not bool for k,v in g.items()):raise ValidationError('invalid predicate facts')
            gc=ont.closure(g)[0];row={'query_id':q,'assessment':'assessable'}
            for n in ('facts','used_facts'):
                f=run['proposals'][q][n];actual=set(f.items());gold=set(g.items())
                row[n]={'tp':len(actual&gold),'fp':len(actual-gold),'fn':len(gold-actual),'exact':f==g,'closure_exact':ont.closure(f)[0]==gc}
            rows.append(row)
    if seen!=qs.keys():raise ValidationError('incomplete facts')
    result=meta(run_path,labels_path,rev,sorted(reviewers),provenance,attest)
    result['per_query']=rows;result['assessable_queries']=sum(r['assessment']=='assessable' for r in rows)
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--run',type=Path,required=True);p.add_argument('--kind',choices=('pair','fact'),default='pair')
    m=p.add_mutually_exclusive_group(required=True);m.add_argument('--template',type=Path);m.add_argument('--judgments',type=Path)
    p.add_argument('--out',type=Path);p.add_argument('--provenance',choices=('preliminary','human_declared'));p.add_argument('--attest-human',action='store_true');a=p.parse_args()
    try:
        if a.template:print(f'{template(a.run,a.template,a.kind)} blank review rows')
        else:
            if not a.out or not a.provenance:raise ValidationError('--out and explicit --provenance required')
            fn=score_pairs if a.kind=='pair' else score_facts
            write_json(a.out,fn(a.run,a.judgments,a.provenance,a.attest_human));print('wrote provenance-labeled descriptive diagnostics')
    except (OSError,ValueError,TypeError,KeyError) as e:p.exit(2,f'error: {e}\n')
if __name__=='__main__':main()
