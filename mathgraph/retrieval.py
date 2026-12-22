"""Deterministic lexical retrieval baselines; no task labels or condition facts used."""
from collections import Counter
from math import log, sqrt
import re
import unicodedata
from .checker import ValidationError

METHODS = ('bm25', 'tfidf')

def tokenize(text):
    if not isinstance(text, str):
        raise ValidationError('search text must be a string')
    # Case and accent normalization; hyphens split words, no stemming or synonyms.
    normalized = ''.join(c for c in unicodedata.normalize('NFKD', text.casefold())
                         if not unicodedata.combining(c))
    return re.findall(r'[^\W_]+', normalized, flags=re.UNICODE)


def document_text(record):
    # Deliberately exclude task, IDs, conditions, review labels and query judgments.
    return ' '.join(record[field] for field in ('title', 'statement', 'conclusion'))


class LexicalIndex:
    def __init__(self, records):
        self.records = {r['statement_id']: r for r in records}
        if not records or len(self.records) != len(records):
            raise ValidationError('index needs nonempty records with unique IDs')
        self.counts = {sid: Counter(tokenize(document_text(r))) for sid,r in self.records.items()}
        self.lengths = {sid: sum(c.values()) for sid,c in self.counts.items()}
        self.df = Counter(t for c in self.counts.values() for t in c)
        self.n = len(self.records)
        self.avgdl = sum(self.lengths.values()) / self.n
        if not self.avgdl:
            raise ValidationError('empty searchable corpus')
        self.idf = {t: log((self.n+1)/(df+1))+1 for t,df in self.df.items()}
        self.norms = {sid: sqrt(sum((n*self.idf[t])**2 for t,n in c.items())) for sid,c in self.counts.items()}

    def search(self, text, method='bm25', k=5):
        if method not in METHODS:
            raise ValidationError('unknown retrieval method')
        if type(k) is not int or k <= 0:
            raise ValidationError('k must be a positive integer')
        query = Counter(tokenize(text))
        # BM25 uses unique query terms; TF-IDF uses raw query term frequency.
        qnorm = sqrt(sum((n*self.idf[t])**2 for t,n in query.items() if t in self.idf))
        hits = []
        for sid, counts in self.counts.items():
            overlap = sorted(query.keys() & counts.keys())
            if method == 'bm25':
                k1,b = 1.2,0.75
                score = sum(log(1+(self.n-self.df[t]+0.5)/(self.df[t]+0.5)) * counts[t]*(k1+1) /
                            (counts[t]+k1*(1-b+b*self.lengths[sid]/self.avgdl)) for t in overlap)
            else:
                norm = qnorm*self.norms[sid]
                score = sum(query[t]*counts[t]*self.idf[t]**2 for t in overlap)/norm if norm else 0.0
            if score > 0:
                hits.append({'statement_id':sid, 'title':self.records[sid]['title'], 'score':score, 'matched_terms':overlap})
        hits.sort(key=lambda x:(-x['score'],x['statement_id']))
        return hits[:k]
