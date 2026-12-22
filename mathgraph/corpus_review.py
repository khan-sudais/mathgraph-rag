"""Review-only expanded corpus. No benchmark or independent accuracy claim."""
import argparse
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
from .checker import load_corpus, load_jsonl, decide, ValidationError
from .graph import load_graph, GraphIndex
from .retrieval import LexicalIndex

def digest(path):
    return sha256(path.read_bytes()).hexdigest()

def validate(baseline=Path('archive/data'), expanded=Path('archive/data_expanded')):
    b=json.loads((baseline/'manifest.json').read_text(encoding='utf8'))
    e=json.loads((expanded/'manifest.json').read_text(encoding='utf8'))
    for folder,manifest in [(baseline,b),(expanded,e)]:
        if any(digest(folder/f)!=h for f,h in manifest['hashes'].items()):
            raise ValidationError('manifest hash mismatch')
    if e['baseline_manifest_sha256']!=digest(baseline/'manifest.json'):
        raise ValidationError('baseline manifest mismatch')
    if e['status']!='review_only': raise ValidationError('expected review-only corpus')
    old=load_corpus(baseline); new=load_corpus(expanded)
    oldids={r['statement_id']:r for r in old}; newids={r['statement_id']:r for r in new}
    if not oldids.keys()<=newids.keys(): raise ValidationError('missing legacy records')
    if set(newids)-set(oldids)!=set(e['new_record_ids']): raise ValidationError('new ID mismatch')
    if {s for s in oldids if oldids[s]!=newids[s]}!=set(e['revised_record_ids']): raise ValidationError('revised ID mismatch')
    og=load_graph(baseline,old); ng=load_graph(expanded,new)
    if any(ng.edges.get(i)!=edge for i,edge in og.edges.items()): raise ValidationError('legacy edge changed')
    sources=load_jsonl(expanded/'sources.jsonl','source_id')
    if e['counts']!={'records':len(new),'edges':len(ng.edges),'sources':len(sources)}: raise ValidationError('count mismatch')
    return {'status':'review_only','baseline':og.stats(),'expanded':ng.stats(),'sources':len(sources),'new_records':e['new_record_ids'],'revised_records':e['revised_record_ids'],'independent_review':'pending','benchmark':'not included in expanded corpus'},new,ng

def validate_batch2(baseline=Path('archive/data'), parent=Path('archive/data_expanded'), expanded=Path('archive/data_expanded_batch2')):
    _, old, old_graph=validate(baseline,parent)
    report, records, graph=validate(baseline,expanded)
    m=json.loads((expanded/'manifest.json').read_text(encoding='utf8'))
    if m['parent_manifest_sha256']!=digest(parent/'manifest.json'):
        raise ValidationError('parent manifest mismatch')
    if any(not (expanded/f).read_bytes().startswith((parent/f).read_bytes()) for f in ('statements.jsonl','sources.jsonl','edges.jsonl')):
        raise ValidationError('parent corpus must be an unchanged prefix')
    old_ids={r['statement_id'] for r in old}
    if set(graph.records)-old_ids!=set(m['batch2_record_ids']):
        raise ValidationError('batch2 record ID mismatch')
    if set(graph.edges)-set(old_graph.edges)!=set(m['batch2_edge_ids']):
        raise ValidationError('batch2 edge ID mismatch')
    for edge in graph.edges.values():
        if edge['relation']=='alternative_for' and graph.records[edge['source']]['task']!=graph.records[edge['target']]['task']:
            raise ValidationError('alternative_for task mismatch')
    report['batch']=2
    report['parent']=old_graph.stats()
    report['batch2_record_ids']=m['batch2_record_ids']
    report['batch2_edge_count']=len(m['batch2_edge_ids'])
    return report,records,graph

def validate_batch3(baseline=Path('archive/data'), parent=Path('archive/data_expanded_batch2'), expanded=Path('archive/data_expanded_batch3')):
    _, old, old_graph=validate_batch2(baseline,Path('archive/data_expanded'),parent)
    report, records, graph=validate(baseline,expanded)
    m=json.loads((expanded/'manifest.json').read_text(encoding='utf8'))
    if m['parent_manifest_sha256']!=digest(parent/'manifest.json'):
        raise ValidationError('batch3 parent manifest mismatch')
    if any(not (expanded/f).read_bytes().startswith((parent/f).read_bytes()) for f in ('statements.jsonl','sources.jsonl','edges.jsonl')):
        raise ValidationError('batch3 parent corpus must be unchanged prefix')
    if set(graph.records)-set(old_graph.records)!=set(m['batch3_record_ids']) or set(graph.edges)-set(old_graph.edges)!=set(m['batch3_edge_ids']):
        raise ValidationError('batch3 ID mismatch')
    for e in graph.edges.values():
        if e['relation']=='alternative_for' and graph.records[e['source']]['task']!=graph.records[e['target']]['task']:
            raise ValidationError('alternative_for task mismatch')
    if any(graph.records[i].get('record_kind')!='theorem' for i in m['batch3_record_ids']):
        raise ValidationError('batch3 record kind mismatch')
    report.update(batch=3,parent=old_graph.stats(),batch3_record_ids=m['batch3_record_ids'],batch3_edge_count=len(m['batch3_edge_ids']))
    return report, records, graph

def validate_batch4(baseline=Path('archive/data'), parent=Path('archive/data_expanded_batch3'), expanded=Path('archive/data_expanded_batch4')):
    _, old, old_graph=validate_batch3(baseline,Path('archive/data_expanded_batch2'),parent)
    report, records, graph=validate(baseline,expanded)
    m=json.loads((expanded/'manifest.json').read_text(encoding='utf8'))
    if m['parent_manifest_sha256']!=digest(parent/'manifest.json'):
        raise ValidationError('batch4 parent manifest mismatch')
    if any(not (expanded/f).read_bytes().startswith((parent/f).read_bytes()) for f in ('statements.jsonl','sources.jsonl','edges.jsonl')):
        raise ValidationError('batch4 parent corpus must be unchanged prefix')
    if set(graph.records)-set(old_graph.records)!=set(m['batch4_record_ids']) or set(graph.edges)-set(old_graph.edges)!=set(m['batch4_edge_ids']):
        raise ValidationError('batch4 ID mismatch')
    for e in graph.edges.values():
        if e['relation']=='alternative_for' and graph.records[e['source']]['task']!=graph.records[e['target']]['task']:
            raise ValidationError('alternative_for task mismatch')
    if any(graph.records[i].get('record_kind') not in ('theorem','algorithm') for i in m['batch4_record_ids']):
        raise ValidationError('batch4 record kind mismatch')
    report.update(batch=4,parent=old_graph.stats(),batch4_record_ids=m['batch4_record_ids'],batch4_edge_count=len(m['batch4_edge_ids']))
    return report, records, graph

def validate_batch5(baseline=Path('archive/data'), parent=Path('archive/data_expanded_batch4'), expanded=Path('archive/data_expanded_batch5')):
    _, old, old_graph=validate_batch4(baseline,Path('archive/data_expanded_batch3'),parent)
    report, records, graph=validate(baseline,expanded)
    m=json.loads((expanded/'manifest.json').read_text(encoding='utf8'))
    if m['parent_manifest_sha256']!=digest(parent/'manifest.json'):
        raise ValidationError('batch5 parent manifest mismatch')
    if any(not (expanded/f).read_bytes().startswith((parent/f).read_bytes()) for f in ('statements.jsonl','sources.jsonl','edges.jsonl')):
        raise ValidationError('batch5 parent corpus must be unchanged prefix')
    if set(graph.records)-set(old_graph.records)!=set(m['batch5_record_ids']) or set(graph.edges)-set(old_graph.edges)!=set(m['batch5_edge_ids']):
        raise ValidationError('batch5 ID mismatch')
    for e in graph.edges.values():
        if e['relation']=='alternative_for' and graph.records[e['source']]['task']!=graph.records[e['target']]['task']:
            raise ValidationError('alternative_for task mismatch')
    if any(graph.records[i].get('record_kind') not in ('theorem','algorithm') for i in m['batch5_record_ids']):
        raise ValidationError('batch5 record kind mismatch')
    report.update(batch=5,parent=old_graph.stats(),batch5_record_ids=m['batch5_record_ids'],batch5_edge_count=len(m['batch5_edge_ids']))
    return report, records, graph

def main():
    p=argparse.ArgumentParser(description=__doc__)
    a=p.add_mutually_exclusive_group();a.add_argument('--text');a.add_argument('--record')
    p.add_argument('--batch',type=int,choices=[1,2,3,4,5],default=1);p.add_argument('--facts',default='{}');p.add_argument('--graph',action='store_true');p.add_argument('--k',type=int,default=5);p.add_argument('--out',type=Path)
    args=p.parse_args()
    try:
        result,records,g={1:validate,2:validate_batch2,3:validate_batch3,4:validate_batch4,5:validate_batch5}[args.batch]()
        if args.text is not None:
            index=GraphIndex(records,g) if args.graph else LexicalIndex(records)
            result={'status':'raw_retrieval_review_only','query':args.text,'hits':index.search(args.text,k=args.k),'note':'No scope or condition filtering; not recommendations.'}
        if args.record is not None:
            r=g.records[args.record]
            result={'status':'record_review_only','record':r,'neighbors':g.neighbors(args.record),'condition_check':asdict(decide(r,json.loads(args.facts),r['task'])),'note':'Caller selected record; checks its encoded assumptions, not query relevance or proof.'}
        text=json.dumps(result,indent=2,ensure_ascii=True,allow_nan=False)+'\n'
        if args.out: args.out.write_text(text,encoding='utf8')
        else: print(text,end='')
    except (OSError,ValueError,TypeError,KeyError) as exc: p.exit(2,f'error: {exc}\n')
if __name__=='__main__': main()
