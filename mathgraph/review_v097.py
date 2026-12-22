"""Opt-in reviewed-corpus candidate; historical v0.9.6 modules are unchanged."""
import argparse
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path

from .checker import Decision, ValidationError, load_jsonl
from .graph import TypedGraph

DATA = Path(__file__).resolve().parents[1] / 'archive' / 'data_revision_v097'
PARENT = DATA.parent / 'data_expanded_batch5'


class Ontology:
    def __init__(self, document):
        predicates = document['predicates']
        if not isinstance(predicates, dict) or not predicates or any(
            not isinstance(k, str) or not k or not isinstance(v, str) or not v.strip()
            for k, v in predicates.items()
        ):
            raise ValidationError('invalid predicate registry')
        self.predicates = frozenset(predicates)
        self.rules = tuple((r['premise'], r['conclusion'], r['reason']) for r in document['implications'])
        self.exclusions = tuple(tuple(x) for x in document['mutual_exclusions'])
        pairs = set()
        for p, q, reason in self.rules:
            if p not in self.predicates or q not in self.predicates or p == q or not reason.strip() or (p,q) in pairs:
                raise ValidationError('invalid or duplicate implication')
            pairs.add((p,q))
        for pair in self.exclusions:
            if len(pair) != 2 or pair[0] == pair[1] or not set(pair) <= self.predicates:
                raise ValidationError('invalid exclusion')

    def closure(self, facts):
        if not isinstance(facts, dict):
            raise ValidationError('facts must be an object')
        for p, val in facts.items():
            if p not in self.predicates:
                raise ValidationError('unknown or retired predicate: ' + str(p))
            if val is not None and type(val) is not bool:
                raise ValidationError('expected Boolean or null: ' + p)
        result, trace = dict(facts), []
        def force(p, value, rule):
            old = result.get(p)
            if old is not None and old is not value:
                raise ValidationError(f'contradiction: {rule}; {p}={old}')
            if old is None:
                result[p] = value
                trace.append({'rule':rule,'derived':p,'value':value})
                return True
            return False
        changed = True
        while changed:
            changed = False
            for p, q, _ in self.rules:
                if result.get(p) is True:
                    changed |= force(q, True, f'{p} -> {q}')
                if result.get(q) is False:
                    changed |= force(p, False, f'not {q} -> not {p} (contrapositive)')
            for p, q in self.exclusions:
                if result.get(p) is True:
                    changed |= force(q, False, f'{p} excludes {q}')
                if result.get(q) is True:
                    changed |= force(p, False, f'{q} excludes {p}')
        return result, trace

    def validate_statement(self, statement):
        for k in ('statement_id','title','task','statement','conclusion','review_status'):
            if not isinstance(statement.get(k),str) or not statement[k].strip():
                raise ValidationError('invalid statement field: '+k)
        conditions = statement.get('required_all')
        if not isinstance(conditions,list) or not conditions:
            raise ValidationError('required_all must be nonempty')
        facts = {}
        for c in conditions:
            if not isinstance(c, dict) or set(c) != {'predicate','value'} or type(c['value']) is not bool or not isinstance(c['predicate'],str):
                raise ValidationError('malformed condition')
            p = c['predicate']
            if p in facts:
                raise ValidationError('duplicate condition: '+p)
            facts[p] = c['value']
        self.closure(facts)

    def decide(self, statement, facts):
        # Applicability only. No supplied query-task field is consumed; relevance is separate.
        self.validate_statement(statement)
        resolved, _ = self.closure(facts)
        yes, no, unknown = [], [], []
        for c in statement['required_all']:
            p, expected = c['predicate'], c['value']
            val = resolved.get(p)
            label = f'{p}={str(expected).lower()}'
            (unknown if val is None else yes if val is expected else no).append(label)
        return Decision(statement['statement_id'], 'guarantee_not_met' if no else 'unknown' if unknown else 'supported', tuple(yes),tuple(no),tuple(unknown))


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def load_revision(directory=DATA, parent=PARENT):
    directory = Path(directory)
    manifest = json.loads((directory/'manifest.json').read_text(encoding='utf-8'))
    if manifest['parent_manifest_sha256'] != sha(Path(parent)/'manifest.json'):
        raise ValidationError('parent manifest mismatch')
    if set(manifest['hashes']) != {'statements.jsonl','edges.jsonl','sources.jsonl','ontology.json'}:
        raise ValidationError('incomplete manifest')
    if any(sha(directory/f) != h for f,h in manifest['hashes'].items()):
        raise ValidationError('revision hash mismatch')
    ontology = Ontology(json.loads((directory/'ontology.json').read_text(encoding='utf-8')))
    records = load_jsonl(directory/'statements.jsonl','statement_id')
    source_ids = {s['source_id'] for s in load_jsonl(directory/'sources.jsonl','source_id')}
    for r in records:
        ontology.validate_statement(r)
        refs = r.get('source_ids')
        if not isinstance(refs,list) or not refs or any(not isinstance(x,str) or x not in source_ids for x in refs):
            raise ValidationError('unresolved source: '+r['statement_id'])
    edges = load_jsonl(directory/'edges.jsonl','edge_id')
    graph = TypedGraph(records, edges, source_ids)
    for e in edges:
        if e['relation']=='alternative_for' and graph.records[e['source']]['task']!=graph.records[e['target']]['task']:
            raise ValidationError('alternative_for mismatch')
    if manifest['counts'] != {'records':len(records),'edges':len(edges),'sources':len(source_ids)}:
        raise ValidationError('revision counts mismatch')
    used = {c['predicate'] for r in records for c in r['required_all']}
    if used != ontology.predicates:
        raise ValidationError('predicate glossary coverage mismatch')
    return manifest, ontology, graph


def main():
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--validate',action='store_true')
    mode.add_argument('--statement')
    p.add_argument('--facts-file',type=Path)
    a = p.parse_args()
    try:
        manifest, ontology, graph = load_revision()
        if a.validate:
            result={'status':manifest['status'],'counts':manifest['counts'],'predicates':len(ontology.predicates),'implications':len(ontology.rules),'graph':graph.stats()}
        else:
            if a.facts_file is None or a.statement not in graph.records:
                raise ValidationError('provide --facts-file and a valid statement ID')
            facts = json.loads(a.facts_file.read_text(encoding='utf-8-sig'))
            resolved, derivations = ontology.closure(facts)
            result={'status':'candidate_scope_check_not_relevance_or_proof','decision':asdict(ontology.decide(graph.records[a.statement],facts)),'resolved_facts':resolved,'derivations':derivations}
        print(json.dumps(result,indent=2,ensure_ascii=True))
    except (ValidationError, OSError, ValueError) as e:
        p.exit(2,f'error: {e}\n')


if __name__=='__main__':
    main()
