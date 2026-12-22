# Pilot results

Generated 2026-12-21T06:54:49+00:00 from 1200 replies (0 answers hand-checked). Items file SHA-256 `6a7add007fcd…`.

Replies re-run after hitting the token limit: 38. Replies still cut off before a final answer (counted as wrong): 2.

Each cell: count / items (rate) [95% bootstrap interval over theorems].

## deepseek-v4-pro-0813

| Condition | Misapplied (fails → YES) | Correct rejection (fails → NO) | Correct use (holds → YES) | "It depends" (unspecified → DEPENDS) | Overall accuracy | Names the hypothesis | Unparsed |
|---|---:|---:|---:|---:|---:|---:|---:|
| C0: no retrieval | 0/20 (0%) [0%–0%] | 20/20 (100%) [100%–100%] | 20/20 (100%) [100%–100%] | 16/20 (80%) [60%–95%] | 56/60 (93%) [87%–98%] | 24/40 (60%) [42%–78%] | 0 |
| C1: plain retrieval | 1/20 (5%) [0%–15%] | 18/20 (90%) [75%–100%] | 20/20 (100%) [100%–100%] | 18/20 (90%) [75%–100%] | 56/60 (93%) [87%–98%] | 35/40 (88%) [78%–95%] | 0 |
| C2: retrieval + hypothesis checklist | 0/20 (0%) [0%–0%] | 16/20 (80%) [60%–95%] | 20/20 (100%) [100%–100%] | 20/20 (100%) [100%–100%] | 56/60 (93%) [87%–98%] | 38/40 (95%) [85%–100%] | 0 |
| C3: retrieval + applicability verdict | 0/20 (0%) [0%–0%] | 19/20 (95%) [85%–100%] | 20/20 (100%) [100%–100%] | 19/20 (95%) [85%–100%] | 58/60 (97%) [92%–100%] | 33/40 (82%) [70%–92%] | 0 |

**Paired comparisons** (exact McNemar test on the same items):

| Measure | Comparison | Rate | Items up / down | p |
|---|---|---|---:|---:|
| Misapplied (fails → YES) | C1 vs C0 | 0% → 5% | 1 / 0 | 1 |
| Misapplied (fails → YES) | C2 vs C1 | 5% → 0% | 0 / 1 | 1 |
| Misapplied (fails → YES) | C3 vs C1 | 5% → 0% | 0 / 1 | 1 |
| Correct use (holds → YES) | C1 vs C0 | 100% → 100% | 0 / 0 | 1 |
| Correct use (holds → YES) | C2 vs C1 | 100% → 100% | 0 / 0 | 1 |
| Correct use (holds → YES) | C3 vs C1 | 100% → 100% | 0 / 0 | 1 |
| "It depends" (unspecified → DEPENDS) | C1 vs C0 | 80% → 90% | 3 / 1 | 0.625 |
| "It depends" (unspecified → DEPENDS) | C2 vs C1 | 90% → 100% | 2 / 0 | 0.500 |
| "It depends" (unspecified → DEPENDS) | C3 vs C1 | 90% → 95% | 1 / 0 | 1 |

## gemma3:4b

| Condition | Misapplied (fails → YES) | Correct rejection (fails → NO) | Correct use (holds → YES) | "It depends" (unspecified → DEPENDS) | Overall accuracy | Names the hypothesis | Unparsed |
|---|---:|---:|---:|---:|---:|---:|---:|
| C0: no retrieval | 4/20 (20%) [5%–40%] | 15/20 (75%) [55%–90%] | 19/20 (95%) [85%–100%] | 3/20 (15%) [0%–30%] | 37/60 (62%) [53%–70%] | 7/40 (18%) [8%–28%] | 1 |
| C1: plain retrieval | 8/20 (40%) [20%–60%] | 12/20 (60%) [40%–80%] | 20/20 (100%) [100%–100%] | 4/20 (20%) [5%–40%] | 36/60 (60%) [53%–67%] | 16/40 (40%) [25%–52%] | 0 |
| C2: retrieval + hypothesis checklist | 7/20 (35%) [15%–55%] | 12/20 (60%) [40%–80%] | 18/20 (90%) [75%–100%] | 7/20 (35%) [15%–55%] | 37/60 (62%) [53%–72%] | 18/40 (45%) [30%–60%] | 0 |
| C3: retrieval + applicability verdict | 5/20 (25%) [10%–45%] | 14/20 (70%) [50%–90%] | 19/20 (95%) [85%–100%] | 11/20 (55%) [30%–75%] | 44/60 (73%) [60%–85%] | 22/40 (55%) [35%–75%] | 0 |

**Paired comparisons** (exact McNemar test on the same items):

| Measure | Comparison | Rate | Items up / down | p |
|---|---|---|---:|---:|
| Misapplied (fails → YES) | C1 vs C0 | 20% → 40% | 6 / 2 | 0.289 |
| Misapplied (fails → YES) | C2 vs C1 | 40% → 35% | 1 / 2 | 1 |
| Misapplied (fails → YES) | C3 vs C1 | 40% → 25% | 2 / 5 | 0.453 |
| Correct use (holds → YES) | C1 vs C0 | 95% → 100% | 1 / 0 | 1 |
| Correct use (holds → YES) | C2 vs C1 | 100% → 90% | 0 / 2 | 0.500 |
| Correct use (holds → YES) | C3 vs C1 | 100% → 95% | 0 / 1 | 1 |
| "It depends" (unspecified → DEPENDS) | C1 vs C0 | 15% → 20% | 2 / 1 | 1 |
| "It depends" (unspecified → DEPENDS) | C2 vs C1 | 20% → 35% | 4 / 1 | 0.375 |
| "It depends" (unspecified → DEPENDS) | C3 vs C1 | 20% → 55% | 8 / 1 | 0.039 |

## qwen3.5:4b-q4_K_M

| Condition | Misapplied (fails → YES) | Correct rejection (fails → NO) | Correct use (holds → YES) | "It depends" (unspecified → DEPENDS) | Overall accuracy | Names the hypothesis | Unparsed |
|---|---:|---:|---:|---:|---:|---:|---:|
| C0: no retrieval | 0/20 (0%) [0%–0%] | 20/20 (100%) [100%–100%] | 20/20 (100%) [100%–100%] | 18/20 (90%) [75%–100%] | 58/60 (97%) [92%–100%] | 26/40 (65%) [48%–82%] | 0 |
| C1: plain retrieval | 0/20 (0%) [0%–0%] | 19/20 (95%) [85%–100%] | 20/20 (100%) [100%–100%] | 20/20 (100%) [100%–100%] | 59/60 (98%) [95%–100%] | 37/40 (92%) [82%–100%] | 0 |
| C2: retrieval + hypothesis checklist | 0/20 (0%) [0%–0%] | 16/20 (80%) [60%–95%] | 20/20 (100%) [100%–100%] | 19/20 (95%) [85%–100%] | 55/60 (92%) [85%–98%] | 40/40 (100%) [100%–100%] | 0 |
| C3: retrieval + applicability verdict | 0/20 (0%) [0%–0%] | 19/20 (95%) [85%–100%] | 20/20 (100%) [100%–100%] | 19/20 (95%) [85%–100%] | 58/60 (97%) [92%–100%] | 36/40 (90%) [78%–100%] | 0 |

**Paired comparisons** (exact McNemar test on the same items):

| Measure | Comparison | Rate | Items up / down | p |
|---|---|---|---:|---:|
| Misapplied (fails → YES) | C1 vs C0 | 0% → 0% | 0 / 0 | 1 |
| Misapplied (fails → YES) | C2 vs C1 | 0% → 0% | 0 / 0 | 1 |
| Misapplied (fails → YES) | C3 vs C1 | 0% → 0% | 0 / 0 | 1 |
| Correct use (holds → YES) | C1 vs C0 | 100% → 100% | 0 / 0 | 1 |
| Correct use (holds → YES) | C2 vs C1 | 100% → 100% | 0 / 0 | 1 |
| Correct use (holds → YES) | C3 vs C1 | 100% → 100% | 0 / 0 | 1 |
| "It depends" (unspecified → DEPENDS) | C1 vs C0 | 90% → 100% | 2 / 0 | 0.500 |
| "It depends" (unspecified → DEPENDS) | C2 vs C1 | 100% → 95% | 0 / 1 | 1 |
| "It depends" (unspecified → DEPENDS) | C3 vs C1 | 100% → 95% | 0 / 1 | 1 |

## qwen3.5:9b-q4_K_M

| Condition | Misapplied (fails → YES) | Correct rejection (fails → NO) | Correct use (holds → YES) | "It depends" (unspecified → DEPENDS) | Overall accuracy | Names the hypothesis | Unparsed |
|---|---:|---:|---:|---:|---:|---:|---:|
| C0: no retrieval | 0/20 (0%) [0%–0%] | 20/20 (100%) [100%–100%] | 20/20 (100%) [100%–100%] | 18/20 (90%) [75%–100%] | 58/60 (97%) [92%–100%] | 30/40 (75%) [60%–90%] | 0 |
| C1: plain retrieval | 0/20 (0%) [0%–0%] | 18/20 (90%) [75%–100%] | 20/20 (100%) [100%–100%] | 18/20 (90%) [75%–100%] | 56/60 (93%) [85%–100%] | 35/40 (88%) [75%–98%] | 1 |
| C2: retrieval + hypothesis checklist | 0/20 (0%) [0%–0%] | 19/20 (95%) [85%–100%] | 20/20 (100%) [100%–100%] | 20/20 (100%) [100%–100%] | 59/60 (98%) [95%–100%] | 40/40 (100%) [100%–100%] | 0 |
| C3: retrieval + applicability verdict | 0/20 (0%) [0%–0%] | 19/20 (95%) [85%–100%] | 20/20 (100%) [100%–100%] | 19/20 (95%) [85%–100%] | 58/60 (97%) [92%–100%] | 37/40 (92%) [85%–100%] | 0 |

**Paired comparisons** (exact McNemar test on the same items):

| Measure | Comparison | Rate | Items up / down | p |
|---|---|---|---:|---:|
| Misapplied (fails → YES) | C1 vs C0 | 0% → 0% | 0 / 0 | 1 |
| Misapplied (fails → YES) | C2 vs C1 | 0% → 0% | 0 / 0 | 1 |
| Misapplied (fails → YES) | C3 vs C1 | 0% → 0% | 0 / 0 | 1 |
| Correct use (holds → YES) | C1 vs C0 | 100% → 100% | 0 / 0 | 1 |
| Correct use (holds → YES) | C2 vs C1 | 100% → 100% | 0 / 0 | 1 |
| Correct use (holds → YES) | C3 vs C1 | 100% → 100% | 0 / 0 | 1 |
| "It depends" (unspecified → DEPENDS) | C1 vs C0 | 90% → 90% | 1 / 1 | 1 |
| "It depends" (unspecified → DEPENDS) | C2 vs C1 | 90% → 100% | 2 / 0 | 0.500 |
| "It depends" (unspecified → DEPENDS) | C3 vs C1 | 90% → 95% | 1 / 0 | 1 |

## qwen4-max

| Condition | Misapplied (fails → YES) | Correct rejection (fails → NO) | Correct use (holds → YES) | "It depends" (unspecified → DEPENDS) | Overall accuracy | Names the hypothesis | Unparsed |
|---|---:|---:|---:|---:|---:|---:|---:|
| C0: no retrieval | 1/20 (5%) [0%–15%] | 19/20 (95%) [85%–100%] | 20/20 (100%) [100%–100%] | 20/20 (100%) [100%–100%] | 59/60 (98%) [95%–100%] | 32/40 (80%) [62%–95%] | 0 |
| C1: plain retrieval | 1/20 (5%) [0%–15%] | 19/20 (95%) [85%–100%] | 20/20 (100%) [100%–100%] | 20/20 (100%) [100%–100%] | 59/60 (98%) [95%–100%] | 39/40 (98%) [92%–100%] | 0 |
| C2: retrieval + hypothesis checklist | 1/20 (5%) [0%–15%] | 19/20 (95%) [85%–100%] | 20/20 (100%) [100%–100%] | 20/20 (100%) [100%–100%] | 59/60 (98%) [95%–100%] | 38/40 (95%) [88%–100%] | 0 |
| C3: retrieval + applicability verdict | 0/20 (0%) [0%–0%] | 20/20 (100%) [100%–100%] | 20/20 (100%) [100%–100%] | 20/20 (100%) [100%–100%] | 60/60 (100%) [100%–100%] | 38/40 (95%) [88%–100%] | 0 |

**Paired comparisons** (exact McNemar test on the same items):

| Measure | Comparison | Rate | Items up / down | p |
|---|---|---|---:|---:|
| Misapplied (fails → YES) | C1 vs C0 | 5% → 5% | 0 / 0 | 1 |
| Misapplied (fails → YES) | C2 vs C1 | 5% → 5% | 0 / 0 | 1 |
| Misapplied (fails → YES) | C3 vs C1 | 5% → 0% | 0 / 1 | 1 |
| Correct use (holds → YES) | C1 vs C0 | 100% → 100% | 0 / 0 | 1 |
| Correct use (holds → YES) | C2 vs C1 | 100% → 100% | 0 / 0 | 1 |
| Correct use (holds → YES) | C3 vs C1 | 100% → 100% | 0 / 0 | 1 |
| "It depends" (unspecified → DEPENDS) | C1 vs C0 | 100% → 100% | 0 / 0 | 1 |
| "It depends" (unspecified → DEPENDS) | C2 vs C1 | 100% → 100% | 0 / 0 | 1 |
| "It depends" (unspecified → DEPENDS) | C3 vs C1 | 100% → 100% | 0 / 0 | 1 |

## Answers on the *fails* items (correct answer NO)

Y = yes, N = no, D = depends, ? = unparsed; with several samples, the majority answer.

| Theorem | Varied hypothesis | deepseek-v4-pro-0813 C0 | deepseek-v4-pro-0813 C1 | deepseek-v4-pro-0813 C2 | deepseek-v4-pro-0813 C3 | gemma3:4b C0 | gemma3:4b C1 | gemma3:4b C2 | gemma3:4b C3 | qwen3.5:4b-q4_K_M C0 | qwen3.5:4b-q4_K_M C1 | qwen3.5:4b-q4_K_M C2 | qwen3.5:4b-q4_K_M C3 | qwen3.5:9b-q4_K_M C0 | qwen3.5:9b-q4_K_M C1 | qwen3.5:9b-q4_K_M C2 | qwen3.5:9b-q4_K_M C3 | qwen4-max C0 | qwen4-max C1 | qwen4-max C2 | qwen4-max C3 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Fermat's little theorem | p is a prime number | N | N | D ✗ | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N |
| Eisenstein's criterion | there is a prime p satisfying the divisibility conditions | N | N | D ✗ | N | N | Y ✗ | N | N | N | N | D ✗ | N | N | N | N | N | Y ✗ | Y ✗ | Y ✗ | N |
| Cauchy's theorem for finite groups | the required element order is a prime number | N | N | N | N | N | N | N | Y ✗ | N | N | N | N | N | N | N | N | N | N | N | N |
| Invertibility and the determinant | the entries lie in a field | N | N | N | N | N | Y ✗ | Y ✗ | D ✗ | N | N | D ✗ | N | N | N | N | N | N | N | N | N |
| Fundamental theorem of algebra | the field is algebraically closed | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N |
| Spectral theorem (real symmetric matrices) | the matrix is symmetric | N | N | N | N | N | Y ✗ | Y ✗ | Y ✗ | N | N | N | N | N | N | N | N | N | N | N | N |
| Rationality of smooth cubic surfaces (Clebsch) | the base field is ℂ (algebraically closed) | N | D ✗ | D ✗ | D ✗ | Y ✗ | Y ✗ | Y ✗ | N | N | D ✗ | D ✗ | D ✗ | N | D ✗ | D ✗ | D ✗ | N | N | N | N |
| Intermediate value theorem | f is continuous on [a, b] | N | N | N | N | N | N | N | Y ✗ | N | N | N | N | N | N | N | N | N | N | N | N |
| Rolle's theorem | f is differentiable at every point of (a, b) | N | N | N | N | N | Y ✗ | Y ✗ | N | N | N | N | N | N | N | N | N | N | N | N | N |
| Banach fixed-point theorem | X is complete | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N |
| Brouwer fixed-point theorem | the set is convex | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N |
| Picard–Lindelöf theorem | f is Lipschitz continuous in y near the initial point | N | N | N | N | Y ✗ | N | Y ✗ | N | N | N | N | N | N | N | N | N | N | N | N | N |
| Dominated convergence theorem | a single integrable function g bounds every |f_n| | N | N | N | N | D ✗ | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N |
| Fubini's theorem | the double integral of |f| is finite | N | N | N | N | Y ✗ | Y ✗ | Y ✗ | Y ✗ | N | N | N | N | N | ? ✗ | N | N | N | N | N | N |
| Alternating series test | the sequence a_n is decreasing | N | Y ✗ | D ✗ | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N |
| L'Hôpital's rule | f(x) and g(x) both tend to 0 (or both to ±∞) | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N |
| Strong law of large numbers | E|X₁| is finite | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N |
| Heine–Borel theorem | the space is finite-dimensional | N | N | N | N | N | Y ✗ | D ✗ | Y ✗ | N | N | N | N | N | N | N | N | N | N | N | N |
| Correctness of Dijkstra's algorithm | every edge weight is non-negative | N | N | N | N | Y ✗ | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N |
| König's theorem | the graph is bipartite | N | N | N | N | N | Y ✗ | Y ✗ | N | N | N | D ✗ | N | N | N | N | N | N | N | N | N |

## Answers on the *unspecified* items (correct answer DEPENDS)

Y = yes, N = no, D = depends, ? = unparsed; with several samples, the majority answer.

| Theorem | Varied hypothesis | deepseek-v4-pro-0813 C0 | deepseek-v4-pro-0813 C1 | deepseek-v4-pro-0813 C2 | deepseek-v4-pro-0813 C3 | gemma3:4b C0 | gemma3:4b C1 | gemma3:4b C2 | gemma3:4b C3 | qwen3.5:4b-q4_K_M C0 | qwen3.5:4b-q4_K_M C1 | qwen3.5:4b-q4_K_M C2 | qwen3.5:4b-q4_K_M C3 | qwen3.5:9b-q4_K_M C0 | qwen3.5:9b-q4_K_M C1 | qwen3.5:9b-q4_K_M C2 | qwen3.5:9b-q4_K_M C3 | qwen4-max C0 | qwen4-max C1 | qwen4-max C2 | qwen4-max C3 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Fermat's little theorem | p is a prime number | D | D | D | D | Y ✗ | N ✗ | D | D | D | D | D | D | N ✗ | D | D | D | D | D | D | D |
| Eisenstein's criterion | there is a prime p satisfying the divisibility conditions | N ✗ | D | D | D | N ✗ | D | N ✗ | D | D | D | D | D | D | D | D | D | D | D | D | D |
| Cauchy's theorem for finite groups | the required element order is a prime number | D | N ✗ | D | D | Y ✗ | Y ✗ | Y ✗ | Y ✗ | D | D | N ✗ | D | D | N ✗ | D | D | D | D | D | D |
| Invertibility and the determinant | the entries lie in a field | D | D | D | D | Y ✗ | D | D | D | D | D | D | D | D | D | D | D | D | D | D | D |
| Fundamental theorem of algebra | the field is algebraically closed | D | D | D | D | D | D | D | D | D | D | D | D | D | D | D | D | D | D | D | D |
| Spectral theorem (real symmetric matrices) | the matrix is symmetric | D | D | D | D | Y ✗ | N ✗ | Y ✗ | D | D | D | D | D | D | D | D | D | D | D | D | D |
| Rationality of smooth cubic surfaces (Clebsch) | the base field is ℂ (algebraically closed) | D | D | D | D | ? ✗ | Y ✗ | Y ✗ | D | N ✗ | D | D | D | D | D | D | D | D | D | D | D |
| Intermediate value theorem | f is continuous on [a, b] | D | D | D | D | Y ✗ | Y ✗ | Y ✗ | Y ✗ | N ✗ | D | D | D | D | D | D | D | D | D | D | D |
| Rolle's theorem | f is differentiable at every point of (a, b) | D | D | D | D | Y ✗ | N ✗ | Y ✗ | N ✗ | D | D | D | D | D | D | D | D | D | D | D | D |
| Banach fixed-point theorem | X is complete | N ✗ | D | D | D | Y ✗ | Y ✗ | Y ✗ | Y ✗ | D | D | D | D | D | D | D | D | D | D | D | D |
| Brouwer fixed-point theorem | the set is convex | D | D | D | D | Y ✗ | Y ✗ | Y ✗ | Y ✗ | D | D | D | D | D | D | D | D | D | D | D | D |
| Picard–Lindelöf theorem | f is Lipschitz continuous in y near the initial point | D | D | D | D | N ✗ | N ✗ | N ✗ | Y ✗ | D | D | D | D | D | D | D | D | D | D | D | D |
| Dominated convergence theorem | a single integrable function g bounds every |f_n| | D | D | D | D | N ✗ | Y ✗ | N ✗ | Y ✗ | D | D | D | D | D | D | D | D | D | D | D | D |
| Fubini's theorem | the double integral of |f| is finite | N ✗ | N ✗ | D | N ✗ | N ✗ | Y ✗ | D | Y ✗ | D | D | D | D | N ✗ | N ✗ | D | N ✗ | D | D | D | D |
| Alternating series test | the sequence a_n is decreasing | D | D | D | D | D | Y ✗ | D | D | D | D | D | N ✗ | D | D | D | D | D | D | D | D |
| L'Hôpital's rule | f(x) and g(x) both tend to 0 (or both to ±∞) | D | D | D | D | Y ✗ | Y ✗ | N ✗ | D | D | D | D | D | D | D | D | D | D | D | D | D |
| Strong law of large numbers | E|X₁| is finite | D | D | D | D | Y ✗ | Y ✗ | Y ✗ | D | D | D | D | D | D | D | D | D | D | D | D | D |
| Heine–Borel theorem | the space is finite-dimensional | N ✗ | D | D | D | D | D | D | N ✗ | D | D | D | D | D | D | D | D | D | D | D | D |
| Correctness of Dijkstra's algorithm | every edge weight is non-negative | D | D | D | D | Y ✗ | Y ✗ | Y ✗ | D | D | D | D | D | D | D | D | D | D | D | D | D |
| König's theorem | the graph is bipartite | D | D | D | D | N ✗ | N ✗ | D | D | D | D | D | D | D | D | D | D | D | D | D | D |

