"""Three-valued sufficient-condition checking; not a theorem prover."""
from dataclasses import dataclass, asdict
import json
from pathlib import Path

PREDICATES = frozenset({"finite_directed_graph", "all_weights_nonnegative", "equal_positive_weights", "is_dag", "no_reachable_negative_cycle", "finite_undirected_graph", "valid_source_vertex", "real_edge_weights", "nonempty_graph", "is_connected", "no_negative_cycle", "simple_graph", "undirected_acyclic", "planar_graph", "at_least_three_vertices", "bipartite_graph", "plane_embedding_given", "bipartition_given"})
PREDICATES = PREDICATES | frozenset(['base_modulus_coprime', 'finite_function_domain_larger', 'finite_set_family', 'integer_base', 'integer_congruence_system', 'integer_pair_not_both_zero', 'integer_rhs', 'interior_n_k_selection', 'modulus_gt_one', 'nonnegative_sum_parameters', 'pairwise_coprime_moduli', 'positive_finite_set_sizes', 'positive_integer_pair', 'positive_sum_parameters', 'prime_modulus', 'valid_n_k_selection'])
PREDICATES = PREDICATES | frozenset(['compatible_real_linear_system', 'euclidean_subspace_vector', 'event_finite_positive_partition', 'event_pair', 'finite_event_family', 'finite_integrable_rv_family', 'finite_second_moment_rv_family', 'full_column_rank', 'iid_bernoulli_trials_interior_p', 'mutually_independent_rv_family', 'n_distinct_real_eigenvalues', 'nonnegative_integer_exponent', 'nonnegative_integrable_rv', 'orthogonal_basis_given', 'particular_solution_given', 'positive_conditioning_probability', 'positive_target_probability', 'positive_threshold', 'real_matrix', 'real_rv_finite_second_moment', 'real_square_matrix', 'valid_real_diagonalization'])
RULES = (
    ("equal_positive_weights", "all_weights_nonnegative"),
    ("all_weights_nonnegative", "no_reachable_negative_cycle"),
    ("is_dag", "no_reachable_negative_cycle"),
    ("is_dag", "finite_directed_graph"),
    ("is_dag", "no_negative_cycle"),
    ("all_weights_nonnegative", "no_negative_cycle"),
    ("no_negative_cycle", "no_reachable_negative_cycle"),
    ("valid_source_vertex", "nonempty_graph"),
)

class ValidationError(ValueError):
    pass

@dataclass(frozen=True)
class Decision:
    statement_id: str
    status: str
    satisfied: tuple[str, ...] = ()
    contradicted: tuple[str, ...] = ()
    unknown: tuple[str, ...] = ()


def validate_facts(facts):
    if not isinstance(facts, dict):
        raise ValidationError("facts must be an object")
    for key, value in facts.items():
        if key not in PREDICATES:
            raise ValidationError(f"unknown predicate: {key}")
        if value is not None and type(value) is not bool:
            raise ValidationError(f"{key}: expected true, false or null")


def closure(facts):
    """Forward rules only. Reject contradictory assertions, preserve missing facts."""
    validate_facts(facts)
    result = dict(facts)
    trace = []
    changed = True
    while changed:
        changed = False
        for positive, negative in (("finite_directed_graph", "finite_undirected_graph"), ("finite_undirected_graph", "finite_directed_graph")):
            if result.get(positive) is True:
                if result.get(negative) is True:
                    raise ValidationError("contradiction: graph cannot have both declared types")
                if result.get(negative) is None:
                    result[negative] = False
                    trace.append({"rule": f"{positive} -> not {negative}", "derived": negative, "value": False})
                    changed = True
        for premise, conclusion in RULES:
            if result.get(premise) is True:
                if result.get(conclusion) is False:
                    raise ValidationError(f"contradiction: {premise}=true implies {conclusion}=true")
                if result.get(conclusion) is None:
                    result[conclusion] = True
                    trace.append({"rule": f"{premise} -> {conclusion}", "derived": conclusion, "value": True})
                    changed = True
    return result, trace


def validate_statement(s):
    for k in ("statement_id", "title", "task", "statement", "conclusion", "review_status"):
        if not isinstance(s.get(k), str) or not s[k].strip():
            raise ValidationError(f"missing or invalid statement field: {k}")
    if not isinstance(s.get("source_ids"), list) or not s["source_ids"] or any(not isinstance(x,str) or not x for x in s["source_ids"]):
        raise ValidationError("source_ids must be a nonempty list of IDs")
    conditions = s.get("required_all")
    if not isinstance(conditions, list) or not conditions:
        raise ValidationError("required_all must be a nonempty list")
    seen = {}
    for c in conditions:
        if not isinstance(c, dict) or set(c) != {"predicate", "value"} or type(c["value"]) is not bool or not isinstance(c["predicate"],str):
            raise ValidationError("malformed condition")
        p = c["predicate"]
        if p not in PREDICATES or p in seen:
            raise ValidationError(f"unknown or duplicate condition: {p}")
        seen[p] = c["value"]
    closure(seen)  # reject impossible conjunctive condition sets in this rule system


def decide(statement, facts, task):
    validate_statement(statement)
    resolved, _ = closure(facts)
    sid = statement["statement_id"]
    if task != statement["task"]:
        return Decision(sid, "not_relevant")
    yes, no, unknown = [], [], []
    for c in statement["required_all"]:
        p, expected = c["predicate"], c["value"]
        actual = resolved.get(p)
        label = f"{p}={str(expected).lower()}"
        (unknown if actual is None else yes if actual is expected else no).append(label)
    status = "guarantee_not_met" if no else "unknown" if unknown else "supported"
    return Decision(sid, status, tuple(yes), tuple(no), tuple(unknown))


def evaluate(statements, query):
    facts, trace = closure(query["facts"])
    return {"query_id": query["query_id"], "resolved_facts": facts, "derivations": trace,
            "decisions": [asdict(decide(s, facts, query["task"])) for s in statements]}


def load_jsonl(path, id_key):
    items, seen = [], set()
    for i, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            if not isinstance(row, dict) or not isinstance(row.get(id_key), str) or not row[id_key]:
                raise ValidationError(f"missing {id_key}")
            if row[id_key] in seen:
                raise ValidationError(f"duplicate {id_key}: {row[id_key]}")
            seen.add(row[id_key]); items.append(row)
        except (ValueError, TypeError) as e:
            raise ValidationError(f"{path}:{i}: {e}") from e
    return items


def load_corpus(directory):
    directory = Path(directory)
    sources = load_jsonl(directory / "sources.jsonl", "source_id")
    ids = {s["source_id"] for s in sources}
    statements = load_jsonl(directory / "statements.jsonl", "statement_id")
    for s in statements:
        validate_statement(s)
        if not set(s["source_ids"]) <= ids:
            raise ValidationError(f"unresolved source in {s['statement_id']}")
    return statements
