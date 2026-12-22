"""Loopback-only review workbench for the frozen 100-record draft corpus."""
import argparse
from pathlib import Path
import json
from http.server import HTTPServer
from .dashboard import handler as base_handler
from .expanded_extract import propose
from .checker import closure, load_jsonl, ValidationError, PREDICATES
from .corpus_review import validate_batch5
from .expanded_run import DEV, select, validate_queries
from .scope_first import scoped_base
from .budget_study import adjacency, graph_rank
from .retrieval import LexicalIndex
from .semantic_search import SemanticIndex, OllamaEmbedder, MODEL

ASSETS=Path(__file__).with_name('expanded_dashboard_assets')
NOTE='Draft corpus; explicit caller task and facts. Encoded-condition matches are not verified conclusions. No independent benchmark scores.'

class ExpandedDashboard:
    def __init__(self,embedder_factory=OllamaEmbedder):
        _, self.records, self.graph=validate_batch5()
        self.lookup=self.graph.records
        self.edges=list(self.graph.edges.values())
        self.sources={s['source_id']:s for s in load_jsonl(Path('archive/data_expanded_batch5/sources.jsonl'),'source_id')}
        self.queries=load_jsonl(DEV,'query_id'); validate_queries(self.queries,self.records)
        self.tasks={t:sorted({c['predicate'] for r in self.records if r['task']==t for c in r['required_all']}) for t in sorted({r['task'] for r in self.records})}
        self.lex=LexicalIndex(self.records); self.semantic=None; self.embedder_factory=embedder_factory
    def catalog(self):
        return dict(note=NOTE,records=self.records,edges=self.edges,sources=self.sources,queries=self.queries,stats=self.graph.stats(),tasks=self.tasks,predicates=sorted(PREDICATES))
    def report(self):
        # Fixed saved development evidence only. Never load candidate benchmark questions.
        output={}
        for key,name in [('live','windows-v0.9.3.2-expanded-live-summary.json'),('scope_first','scope-first-offline.json')]:
            d=json.loads((Path('archive/results')/name).read_text(encoding='utf8'))
            output[key]={k:d[k] for k in ('status','execution','query_count','record_count','configuration_count','run_count','configuration_counts')}
        return output
    def dispatch(self,path,body):
        if path=='/api/propose':
            if not isinstance(body,dict) or set(body)!={'text'}: raise ValidationError('invalid proposal request')
            return propose(body['text'])
        if path!='/api/search' or not isinstance(body,dict) or set(body)!={'text','task','facts','method','budget','k'}:
            raise ValidationError('invalid request')
        text,task,facts,method,b,k=(body[x] for x in ('text','task','facts','method','budget','k'))
        if not isinstance(text,str) or not text.strip() or len(text)>4000: raise ValidationError('enter 1–4000 characters')
        if not isinstance(task,str) or task not in self.tasks or method not in ('bm25','tfidf','semantic'): raise ValidationError('choose a valid task and method')
        if type(b) is not int or type(k) is not int or b not in (3,5,10,20,100) or k not in (1,3,5,10) or k>b: raise ValidationError('invalid budget/output limit')
        resolved,derivations=closure(facts)
        model=None
        if method=='semantic':
            # Rebuild on each explicit request to avoid stale vectors after local model updates.
            idx=SemanticIndex(self.records,self.graph,self.embedder_factory(300))
            base=idx.semantic(idx.query_vectors([text])[0]); model=dict(name=MODEL,digest=idx.embedder.digest,dimension=idx.dimension)
        else: base=self.lex.search(text,method,len(self.records))
        scoped=scoped_base(base,self.lookup,task,method)
        scope=set(h['statement_id'] for h in scoped)
        scope_edges=[e for e in self.edges if e['source'] in scope and e['target'] in scope]
        variants={'global_none':base,'global_real':graph_rank(base,self.lookup,adjacency(self.edges),method),'global_alternative':graph_rank(base,self.lookup,adjacency([e for e in self.edges if e['relation']=='alternative_for']),method),'scoped_none':scoped,'scoped_real':graph_rank(scoped,self.lookup,adjacency(scope_edges),'semantic'),'task_lookup':[{'statement_id':s} for s in sorted(scope)]}
        results={}
        for name,rank in variants.items():
            checks,returned,supported=select(self.lookup,rank,task,facts,b,k)
            results[name]=dict(candidates=rank[:b],checks=checks,returned_ids=returned,provisional_supported_ids=supported)
        return dict(note=NOTE,task=task,method=method,budget=b,k=k,scope_size=len(scope),resolved_facts=resolved,derivations=derivations,model=model,variants=results)

def handler(app):
    Base=base_handler(app)
    class Handler(Base):
        def do_GET(self):
            files={'/':('index.html','text/html'),'/app.js':('app.js','text/javascript'),'/style.css':('style.css','text/css')}
            if self.path not in files: return super().do_GET()
            if not self.allowed(): return self.output(403,{'error':'loopback host required'})
            name,kind=files[self.path]; return self.send(200,(ASSETS/name).read_bytes(),kind+'; charset=utf-8')
    return Handler

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--port',type=int,default=8766);a=p.parse_args()
    with HTTPServer(('127.0.0.1',a.port),handler(ExpandedDashboard())) as server:
        print(f'MathGraph-RAG expanded review: http://127.0.0.1:{server.server_port} (Ctrl+C to stop)',flush=True)
        try: server.serve_forever()
        except KeyboardInterrupt: pass
if __name__=='__main__': main()
