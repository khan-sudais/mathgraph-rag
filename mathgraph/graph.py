"""Locally curated typed relationships and deterministic one-hop retrieval.
Edges guide retrieval, never logical inference. No gold labels or query facts used.
"""
from collections import defaultdict
from .checker import ValidationError, load_jsonl
from .retrieval import LexicalIndex

# Fixed development settings; not optimized against benchmark labels.
WEIGHTS = {'alternative_for': 1.0, 'shared_technique': 0.5,
           'uses_technique': 0.65, 'contrasts_scope': 0.25}
SYMMETRIC = {'alternative_for', 'shared_technique', 'contrasts_scope'}
SEEDS = 3
ALPHA = 0.35

class TypedGraph:
    def __init__(self, records, edges, source_ids):
        self.records = {r['statement_id']: r for r in records}
        if not records or len(self.records) != len(records):
            raise ValidationError('graph needs unique nonempty records')
        self.edges = {}
        self.adj = defaultdict(list)
        seen = set()
        for e in edges:
            for f in ('edge_id','source','target','relation','rationale','review_status'):
                if not isinstance(e.get(f),str) or not e[f].strip():
                    raise ValidationError(f'invalid edge field: {f}')
            i,a,b,t = (e[x] for x in ('edge_id','source','target','relation'))
            if a not in self.records or b not in self.records or a == b or t not in WEIGHTS:
                raise ValidationError('invalid endpoints or relationship type')
            key = (min(a,b),max(a,b),t) if t in SYMMETRIC else (a,b,t)
            if i in self.edges or key in seen:
                raise ValidationError('duplicate edge')
            refs=e.get('source_ids')
            if not isinstance(refs,list) or not refs or any(not isinstance(x,str) or x not in source_ids for x in refs):
                raise ValidationError('unresolved edge reference')
            self.edges[i]=dict(e)
            seen.add(key)
            self.adj[a].append((b,i,'forward'))
            if t in SYMMETRIC:
                self.adj[b].append((a,i,'reverse'))
        for a in self.adj: self.adj[a].sort()

    def neighbors(self, sid):
        if sid not in self.records: raise ValidationError('unknown node')
        return [{'statement_id':b,'edge_id':i,'direction':d,
                 'relation':self.edges[i]['relation'], 'source_ids':self.edges[i]['source_ids'],
                 'rationale':self.edges[i]['rationale']} for b,i,d in self.adj.get(sid,[])]

    def stats(self):
        from collections import Counter
        return {'nodes':len(self.records),'edges':len(self.edges),
                'relations':dict(sorted(Counter(e['relation'] for e in self.edges.values()).items())),
                'isolated_nodes':sorted(set(self.records)-{e[f] for e in self.edges.values() for f in ('source','target')})}


def load_graph(data, records):
    sources=load_jsonl(data/'sources.jsonl','source_id')
    return TypedGraph(records,load_jsonl(data/'edges.jsonl','edge_id'),{s['source_id'] for s in sources})

class GraphIndex:
    def __init__(self, records, graph):
        self.lexical=LexicalIndex(records)
        self.graph=graph
        if self.lexical.records.keys()!=graph.records.keys(): raise ValidationError('graph and index mismatch')

    def search(self,text,method='bm25',k=5):
        if type(k) is not int or k<=0: raise ValidationError('k must be positive integer')
        # Same lexical scores as baseline; all positive lexical hits remain candidates.
        base=self.lexical.search(text,method,len(self.lexical.records))
        if not base: return []
        maxscore=base[0]['score']
        lexical={h['statement_id']:h['score']/maxscore for h in base}
        byid={h['statement_id']:h for h in base}
        boosts=defaultdict(float)
        traces={}
        for h in base[:SEEDS]:
            a=h['statement_id']
            for edge in self.graph.neighbors(a):
                b=edge['statement_id']; value=lexical[a]*WEIGHTS[edge['relation']]
                # Max contribution avoids degree-dependent accumulation; ties resolved by seed/edge IDs.
                tie=(a,edge['edge_id'])
                if value>boosts[b] or (value==boosts[b] and tie < traces[b][0]):
                    boosts[b]=value; traces[b]=(tie,dict(edge,seed_id=a))
        hits=[]
        for sid in lexical.keys() | boosts.keys():
            l=lexical.get(sid,0.0); g=boosts.get(sid,0.0)
            hits.append({'statement_id':sid,'title':self.lexical.records[sid]['title'],
                         'score':l+ALPHA*g,'lexical_score_normalized':l,'graph_support':g,
                         'matched_terms':byid.get(sid,{}).get('matched_terms',[]),
                         'expansion_trace':traces[sid][1] if sid in traces else None})
        return sorted(hits,key=lambda h:(-h['score'],h['statement_id']))[:k]
