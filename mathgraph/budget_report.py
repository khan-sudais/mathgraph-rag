"""Export compact summaries, paired results and null control ranges without full rankings."""
import argparse,json
from collections import defaultdict
from pathlib import Path
from statistics import mean
from .budget_study import GRID,MODES

def report(obj):
    grouped=defaultdict(dict)
    for r in obj['runs']:
        key=(r['method'],r['mode'],r['budget'],r['k']); grouped[key].setdefault(r['variant'],{})[r['query_id']]=r['diagnostics']
    comparisons=[]
    for (m,mode,b,k),v in sorted(grouped.items()):
        if not {'none','real'}<=v.keys(): continue
        ids=sorted(v['none']); pairs={}
        for metric in ('recall_at_k','applicable_recall_at_k','applicable_rr_at_k'):
            diffs={q:v['real'][q][metric]-v['none'][q][metric] for q in ids if v['none'][q][metric] is not None and v['real'][q][metric] is not None}
            pairs[metric]={'improved':sum(x>1e-12 for x in diffs.values()),'tied':sum(abs(x)<=1e-12 for x in diffs.values()),'worse':sum(x< -1e-12 for x in diffs.values()),'changes':{q:x for q,x in diffs.items() if abs(x)>1e-12}}
        nulls={n:mean(d['applicable_recall_at_k'] for d in ds.values() if d['applicable_recall_at_k'] is not None) for n,ds in v.items() if n.startswith('null_') and any(d['applicable_recall_at_k'] is not None for d in ds.values())}
        comparisons.append(dict(method=m,mode=mode,budget=b,k=k,paired=pairs,null_applicable_recall={'mean':mean(nulls.values()),'min':min(nulls.values()),'max':max(nulls.values()),'per_seed':nulls} if nulls else None))
    return {key:obj.get(key) for key in ('execution','scope','hashes','source_sha256','parameters','embedding','control_diagnostics','run_count','wall_seconds','summary')} | {'comparisons':comparisons}

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('source',type=Path); p.add_argument('--out',type=Path,required=True); a=p.parse_args()
    result=report(json.loads(a.source.read_text(encoding='utf-8'))); a.out.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n',encoding='utf-8'); print(f"Summary: {result['run_count']} runs, {len(result['comparisons'])} paired comparison groups")
if __name__=='__main__':main()
