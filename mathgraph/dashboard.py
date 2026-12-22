"""Local research dashboard. Run from the project directory; no dependencies."""
import argparse
import json
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer
from .checker import load_corpus, load_jsonl, ValidationError
from .graph import load_graph
from .scope_search import ScopeIndex
from .llm_search import answer, propose_rewrite, strict_json
from .semantic_search import OllamaEmbedder, SemanticIndex

MODEL='qwen3.5:4b-q4_K_M'
ASSETS=Path(__file__).with_name('dashboard_assets')

class Dashboard:
    def __init__(self,data,results=None):
        self.records=load_corpus(data); self.graph=load_graph(data,self.records)
        self.index=ScopeIndex(self.records,self.graph)
        self.sources={s['source_id']:s for s in load_jsonl(data/'sources.jsonl','source_id')}
        self.queries=load_jsonl(data/'retrieval_queries.jsonl','query_id')
        self.results=results; self.semantic=None
    def catalog(self):
        return {'records':self.records,'edges':list(self.graph.edges.values()),'sources':self.sources,'queries':self.queries,'stats':self.graph.stats()}
    def report(self):
        if self.results is None: return {'status':'unavailable'}
        return json.loads(self.results.read_text(encoding='utf-8'))
    def dispatch(self,path,body):
        if not isinstance(body,dict) or set(body)-{'text','method','graph','model'}: raise ValidationError('invalid request fields')
        text=body.get('text'); method=body.get('method','bm25'); graph=body.get('graph',True); model=body.get('model',False)
        if not isinstance(text,str) or not text.strip() or len(text)>4000: raise ValidationError('enter 1–4000 characters')
        if method not in ('bm25','tfidf') or type(graph) is not bool or type(model) is not bool: raise ValidationError('invalid options')
        if path=='/api/search': return answer(self.index,self.sources,text,method,5,graph=graph,model=MODEL if model else None,timeout=300)
        if path=='/api/rewrite': return propose_rewrite(text,MODEL,timeout=300)
        if path=='/api/semantic':
            if self.semantic is None: self.semantic=SemanticIndex(self.records,self.graph,OllamaEmbedder(300))
            idx=self.semantic; v=idx.query_vectors([text])[0]
            return {'note':'Raw retrieval only; no applicability guarantee. Separate from checked recommendations.', 'model':idx.embedder.digest,'dimension':idx.dimension,'hits':{m+('+graph' if g else ''):idx.rank(text,v,m,g,10)[:5] for m in ('bm25','tfidf','semantic') for g in (False,True)}}
        raise ValidationError('unknown endpoint')

def handler(app):
    class Handler(BaseHTTPRequestHandler):
        def allowed(self): return self.headers.get('Host')==f'127.0.0.1:{self.server.server_port}'
        def send(self,status,content,kind):
            self.send_response(status); self.send_header('Content-Type',kind); self.send_header('Content-Length',str(len(content))); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('X-Frame-Options','DENY'); self.send_header('Content-Security-Policy',"default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"); self.end_headers(); self.wfile.write(content)
        def output(self,status,obj): self.send(status,json.dumps(obj,ensure_ascii=True,allow_nan=False).encode(),'application/json; charset=utf-8')
        def do_GET(self):
            if not self.allowed(): return self.output(403,{'error':'loopback host required'})
            assets={'/':('index.html','text/html'),'/app.js':('app.js','text/javascript'),'/style.css':('style.css','text/css')}
            try:
                if self.path in assets:
                    name,kind=assets[self.path]; return self.send(200,(ASSETS/name).read_bytes(),kind+'; charset=utf-8')
                if self.path=='/api/catalog': return self.output(200,app.catalog())
                if self.path=='/api/report': return self.output(200,app.report())
                return self.output(404,{'error':'not found'})
            except (OSError,ValueError) as e: return self.output(500,{'error':str(e)})
        def do_POST(self):
            if not self.allowed() or self.headers.get('X-MathGraph')!='local' or self.headers.get('Origin',f'http://127.0.0.1:{self.server.server_port}')!=f'http://127.0.0.1:{self.server.server_port}': return self.output(403,{'error':'same-origin dashboard required'})
            try:
                n=int(self.headers.get('Content-Length','0'))
                if not 0<n<=32768 or self.headers.get_content_type()!='application/json': raise ValidationError('invalid request size or content type')
                return self.output(200,app.dispatch(self.path,strict_json(self.rfile.read(n))))
            except (ValueError,TypeError,KeyError) as e: return self.output(400,{'error':str(e)})
            except (OSError,RuntimeError) as e: return self.output(503,{'error':str(e)})
    return Handler

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--data',type=Path,default=Path('archive/data')); p.add_argument('--port',type=int,default=8765); p.add_argument('--report',type=Path,default=Path('archive/results/windows-v0.8.2-summary-excerpt.json')); a=p.parse_args()
    app=Dashboard(a.data,a.report if a.report.is_file() else None)
    with HTTPServer(('127.0.0.1',a.port),handler(app)) as server:
        print(f'MathGraph-RAG: http://127.0.0.1:{server.server_port} (Ctrl+C to stop)',flush=True)
        try: server.serve_forever()
        except KeyboardInterrupt: pass
if __name__=='__main__': main()
