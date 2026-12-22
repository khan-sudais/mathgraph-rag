import json
from pathlib import Path
import unittest
import tempfile
from mathgraph.checker import closure, decide, evaluate, load_corpus, load_jsonl, ValidationError

DATA = Path(__file__).resolve().parents[1] / 'archive' / 'data'

class CheckerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.statements = load_corpus(DATA)
        cls.queries = load_jsonl(DATA / 'queries.jsonl', 'query_id')
        cls.by_id = {s['statement_id']: s for s in cls.statements}

    def test_six_development_cases(self):
        # Transcribed from pilot spec table; not independent evaluation labels.
        S,G,U = 'supported','guarantee_not_met','unknown'
        expected = [(S,S,S,G),(G,S,S,G),(G,G,S,G),(G,G,S,S),(U,U,U,G),(U,U,S,S)]
        for q, row in zip(self.queries[:6], expected, strict=True):
            with self.subTest(query=q['query_id']):
                self.assertEqual(tuple(d['status'] for d in evaluate(self.statements[:4],q)['decisions']),row)

    def test_transitive_forward_derivation(self):
        facts, trace = closure({'equal_positive_weights': True})
        self.assertIs(facts['all_weights_nonnegative'], True)
        self.assertIs(facts['no_reachable_negative_cycle'], True)
        self.assertGreaterEqual(len(trace),2)

    def test_dag_implies_no_cycle(self):
        self.assertIs(closure({'is_dag':True})[0]['no_reachable_negative_cycle'],True)

    def test_missing_facts_stay_unknown(self):
        self.assertEqual(closure({}), ({},[]))
        self.assertEqual(decide(self.by_id['SP-DIJKSTRA'],{},'sssp').status,'unknown')

    def test_no_reverse_inference(self):
        self.assertNotIn('all_weights_nonnegative', closure({'no_reachable_negative_cycle':True})[0])

    def test_no_false_antecedent_inference(self):
        self.assertNotIn('no_reachable_negative_cycle', closure({'is_dag':False})[0])

    def test_direct_contradiction(self):
        with self.assertRaises(ValidationError):
            closure({'is_dag':True,'no_reachable_negative_cycle':False})

    def test_transitive_contradiction(self):
        with self.assertRaises(ValidationError):
            closure({'equal_positive_weights':True,'no_reachable_negative_cycle':False})

    def test_invalid_type(self):
        for value in [1,'true',[],0]:
            with self.subTest(value=value), self.assertRaises(ValidationError):
                closure({'is_dag':value})

    def test_unknown_predicate(self):
        with self.assertRaises(ValidationError):
            closure({'typo':True})

    def test_task_mismatch(self):
        self.assertEqual(decide(self.by_id['SP-BF'],{},'reachability').status,'not_relevant')

    def test_contradicted_takes_priority_over_unknown(self):
        d = decide(self.by_id['SP-DIJKSTRA'],{'all_weights_nonnegative':False},'sssp')
        self.assertEqual(d.status,'guarantee_not_met')
        self.assertEqual(d.unknown,('finite_directed_graph=true',))
        self.assertEqual(d.contradicted,('all_weights_nonnegative=true',))

    def test_does_not_mutate_input(self):
        facts = {'is_dag':True}
        closure(facts)
        self.assertEqual(facts,{'is_dag':True})

    def test_duplicate_ids(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'duplicate.jsonl'
            p.write_text('{"id":"x"}\n{"id":"x"}\n')
            with self.assertRaises(ValidationError):
                load_jsonl(p,'id')

    def test_unresolved_source(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            (p/'sources.jsonl').write_text('{"source_id":"other"}\n')
            (p/'statements.jsonl').write_text(json.dumps(self.statements[0])+'\n')
            with self.assertRaises(ValidationError):
                load_corpus(p)

    def test_invalid_duplicate_condition(self):
        s=dict(self.statements[0]); s['required_all']=s['required_all']*2
        with self.assertRaises(ValidationError):
            decide(s,{},'sssp')

    def test_unknown_and_explicit_null_equivalent(self):
        s=self.by_id['SP-DAG']
        self.assertEqual(decide(s,{},'sssp'),decide(s,{'is_dag':None},'sssp'))

    def test_empty_condition_list_rejected(self):
        s=dict(self.statements[0]); s['required_all']=[]
        with self.assertRaises(ValidationError):
            decide(s,{},'sssp')

if __name__ == '__main__':
    unittest.main()
