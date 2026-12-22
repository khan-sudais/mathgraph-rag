"""Review-only controlled-language proposals; never reads query IDs or gold labels."""
import argparse
import json
import re
from .checker import closure, ValidationError, PREDICATES

# Full clauses, not keyword matches. Scope is intentionally limited.
GOALS = {
 'sssp': r'(?:find|compute) (?:single-source shortest (?:paths|distances)|minimum route costs from a source)',
 'apsp': r'(?:find|compute) all-pairs shortest (?:paths|distances)',
 'mst': r'(?:find|compute) a minimum spanning tree',
 'min_spanning_forest': r'(?:find|compute) a minimum spanning forest',
 'topological_order': r'(?:find|compute) a topological (?:order|ordering)',
 'global_negative_cycle_test': r'(?:detect|test for) (?:a )?negative cycle anywhere',
 'planar_edge_bound': r'(?:find|give) (?:an |the )?edge upper bound',
 'bipartite_planar_edge_bound': r'(?:find|give) (?:an |the )?bipartite planar edge bound',
 'left_saturating_matching_criterion': r'(?:find|give) (?:a |the )?hall matching criterion',
 'unordered_selection_count': r'count unordered selections',
 'ordered_selection_count': r'count ordered selections',
 'positive_sum_count': r'count positive integer solutions',
 'nonnegative_sum_count': r'count nonnegative integer solutions',
 'modular_exponent_identity': r'(?:simplify modular powers|find a modular exponent identity)',
 'modular_inverse_criterion': r'(?:find|give) (?:a |the )?modular inverse criterion',
 'simultaneous_congruence_solution': r'solve simultaneous congruences',
 'rank_nullity_identity': r'(?:find|give) (?:the )?rank-nullity identity',
 'least_squares_solution': r'(?:find|compute) (?:a |the )?least-squares solution',
 'orthogonal_projection': r'(?:find|compute) (?:the )?orthogonal projection',
 'matrix_invertibility_criterion': r'(?:find|give) (?:an |the )?invertibility criterion',
 'variance_sum': r'(?:find|compute) (?:the )?variance of a sum',
 'centered_deviation_bound': r'(?:find|give) (?:a |the )?centered deviation bound',
 'probability_tail_bound': r'(?:find|give) (?:a |the )?nonnegative tail bound',
 'conditional_probability': r'(?:find|compute) conditional probability',
 'binomial_probability_mass': r'(?:find|compute) (?:the )?binomial probability mass',
}
# Evidence is the entire matched normalized clause; no hidden facts added.
FACTS = [
 (r'(?:the graph is |given )?(?:a )?finite directed graph', {'finite_directed_graph':True}),
 (r'(?:the graph is |given )?(?:a )?finite undirected graph', {'finite_undirected_graph':True}),
 (r'(?:the graph is |given )?(?:a )?finite directed acyclic graph', {'is_dag':True}),
 (r'(?:the graph is |given )?(?:a )?finite connected simple undirected planar graph', {'finite_undirected_graph':True,'simple_graph':True,'is_connected':True,'planar_graph':True}),
 (r'the graph is (?:nonempty|not empty)', {'nonempty_graph':True}),
 (r'the graph is connected', {'is_connected':True}),
 (r'the graph is disconnected', {'is_connected':False}),
 (r'the graph has at least three vertices', {'at_least_three_vertices':True,'nonempty_graph':True}),
 (r'the graph has (?:one|two) vertices', {'at_least_three_vertices':False,'nonempty_graph':True}),
 (r'(?:all )?edge weights are real', {'real_edge_weights':True}),
 (r'(?:all )?edge weights are equal and positive', {'equal_positive_weights':True,'real_edge_weights':True}),
 (r'(?:all )?edge weights are nonnegative', {'all_weights_nonnegative':True,'real_edge_weights':True}),
 (r'there is a negative edge weight', {'all_weights_nonnegative':False,'equal_positive_weights':False}),
 (r'there is no negative cycle anywhere', {'no_negative_cycle':True}),
 (r'there is a negative cycle anywhere', {'no_negative_cycle':False}),
 (r'(?:a |the )?source vertex is valid', {'valid_source_vertex':True}),
 (r'the graph has a directed cycle', {'is_dag':False}),
 (r'the graph is bipartite', {'bipartite_graph':True}),
 (r'a bipartition is given', {'bipartition_given':True}),
 (r'n and k are integers with 0 <= k <= n', {'valid_n_k_selection':True}),
 (r'n and k are integers with 0 < k < n', {'valid_n_k_selection':True,'interior_n_k_selection':True}),
 (r'the base is an integer', {'integer_base':True}),
 (r'the modulus is an integer greater than one', {'modulus_gt_one':True}),
 (r'the modulus is prime', {'prime_modulus':True}),
 (r'the modulus is composite', {'prime_modulus':False}),
 (r'the base and modulus are coprime', {'base_modulus_coprime':True}),
 (r'the base and modulus are not coprime', {'base_modulus_coprime':False}),
 (r'the moduli are pairwise coprime', {'pairwise_coprime_moduli':True}),
 (r'the moduli are not pairwise coprime', {'pairwise_coprime_moduli':False}),
 (r'(?:a |the )?real matrix is given', {'real_matrix':True}),
 (r'(?:a |the )?real square matrix is given', {'real_matrix':True,'real_square_matrix':True}),
 (r'a compatible real linear system is given', {'compatible_real_linear_system':True}),
 (r'the matrix has full column rank', {'full_column_rank':True}),
 (r'the matrix does not have full column rank', {'full_column_rank':False}),
 (r'a vector and a subspace of a finite-dimensional real euclidean space are given', {'euclidean_subspace_vector':True}),
 (r'an orthogonal basis of the subspace is given', {'orthogonal_basis_given':True}),
 (r'no orthogonal basis of the subspace is given', {'orthogonal_basis_given':False}),
 (r'a finite family of real random variables with finite second moments is given', {'finite_second_moment_rv_family':True}),
 (r'the random variables are mutually independent', {'mutually_independent_rv_family':True}),
 (r'the random variables are dependent', {'mutually_independent_rv_family':False}),
 (r'a real random variable with finite second moment is given', {'real_rv_finite_second_moment':True}),
 (r'a nonnegative integrable random variable is given', {'nonnegative_integrable_rv':True}),
 (r'the threshold is positive', {'positive_threshold':True}),
 (r'the threshold is zero', {'positive_threshold':False}),
 (r'two events are given', {'event_pair':True}),
 (r'the conditioning event has positive probability', {'positive_conditioning_probability':True}),
 (r'the conditioning event has zero probability', {'positive_conditioning_probability':False}),
]

def propose(text):
    if not isinstance(text,str) or not text.strip() or len(text)>4000:
        raise ValidationError('enter 1–4000 characters')
    normalized=' '.join(text.casefold().replace('–','-').replace('—','-').split())
    # Decimal points are not sentence delimiters. Do not split quoted or hypothetical text.
    clauses=[s.strip() for s in re.split(r';|(?<!\d)\.(?=\s|$)|\?(?=\s|$)',normalized) if s.strip()]
    facts={}; evidence=[]; goals=[]; unparsed=[]; conflicts=[]
    # Reject entire input if quote/context/conditional markers occur, rather than interpreting embedded assertions.
    if re.search(r'["“”‘’]|\b(?:if|suppose|hypothetically|imagine|unless|might|perhaps|assume for contradiction)\b',normalized):
        return dict(status='clarify_language',task=None,facts={},evidence=[],goal_evidence=[],unparsed_clauses=[normalized],conflicts=[],resolved_facts={},derivations=[],requires_confirmation=True)
    for clause in clauses:
        matches=[t for t,p in GOALS.items() if re.fullmatch(p,clause)]
        if matches:
            goals.extend({'task':t,'clause':clause} for t in matches);continue
        match=next((f for p,f in FACTS if re.fullmatch(p,clause)),None)
        if match is None:unparsed.append(clause);continue
        for key,val in match.items():
            evidence.append(dict(predicate=key,value=val,clause=clause))
            if key in facts and facts[key] is not val:conflicts.append('conflicting statements for '+key)
            else:facts[key]=val
    resolved={};derivations=[]
    if not conflicts:
        try:resolved,derivations=closure(facts)
        except ValidationError as e:conflicts.append(str(e))
    status='conflict' if conflicts else 'clarify_language' if unparsed else 'clarify_goal' if len(goals)!=1 else 'review_required'
    return dict(status=status,task=goals[0]['task'] if len(goals)==1 else None,facts=facts,evidence=evidence,goal_evidence=goals,unparsed_clauses=unparsed,conflicts=conflicts,resolved_facts=resolved,derivations=derivations,requires_confirmation=True)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--text',required=True);a=p.parse_args()
    try: print(json.dumps(propose(a.text),indent=2,ensure_ascii=True))
    except ValidationError as e:p.exit(2,f'error: {e}\n')
if __name__=='__main__':main()
