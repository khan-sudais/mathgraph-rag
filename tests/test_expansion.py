from pathlib import Path
import unittest
from mathgraph.checker import closure, evaluate, load_corpus, load_jsonl, ValidationError
DATA = Path(__file__).resolve().parents[1]/"archive" / "data"
class ExpansionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.corpus=load_corpus(DATA)
        cls.queries=load_jsonl(DATA/"queries.jsonl","query_id")
    def test_counts(self):
        self.assertEqual(len(self.corpus),20)
        self.assertEqual(len(self.queries),24)
    def test_new_development_cases(self):
        expected={7: 'SSGG', 8: 'GGSS', 9: 'UUGG', 10: 'SS', 11: 'GG', 12: 'UU', 13: 'SS', 14: 'GG', 15: 'SS', 16: 'GG', 17: 'SSS', 18: 'GGG', 19: 'UUU', 20: 'SS', 21: 'GG', 22: 'UU', 23: 'S', 24: 'G'}
        codes={"supported":"S","guarantee_not_met":"G","unknown":"U"}
        for q in self.queries[6:]:
            with self.subTest(query=q["query_id"]):
                decisions=evaluate(self.corpus,q)["decisions"]
                actual="".join(codes[d["status"]] for d in decisions if d["status"]!="not_relevant")
                self.assertEqual(actual,expected[int(q["query_id"][1:])])
    def test_global_cycle_implies_source_specific(self):
        self.assertIs(closure({"no_negative_cycle":True})[0]["no_reachable_negative_cycle"],True)
    def test_source_specific_not_global(self):
        self.assertNotIn("no_negative_cycle",closure({"no_reachable_negative_cycle":True})[0])
    def test_graph_type_exclusion(self):
        self.assertIs(closure({"finite_directed_graph":True})[0]["finite_undirected_graph"],False)
    def test_graph_type_contradiction(self):
        with self.assertRaises(ValidationError):
            closure({"finite_directed_graph":True,"finite_undirected_graph":True})
    def test_dag_global_cycle_contradiction(self):
        with self.assertRaises(ValidationError):
            closure({"is_dag":True,"no_negative_cycle":False})
    def test_dag_type_contradiction(self):
        with self.assertRaises(ValidationError):
            closure({"is_dag":True,"finite_undirected_graph":True})
    def test_source_requires_vertex(self):
        with self.assertRaises(ValidationError):
            closure({"valid_source_vertex":True,"nonempty_graph":False})
    def test_missing_connectivity_not_false(self):
        self.assertNotIn("is_connected",closure({"finite_undirected_graph":True})[0])
