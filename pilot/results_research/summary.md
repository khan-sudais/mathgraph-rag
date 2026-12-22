# Pilot results

Generated 2026-12-21T11:43:09+00:00 from 180 replies (0 answers hand-checked). Items file SHA-256 `9d21b8972106…`.

Replies re-run after hitting the token limit: 0. Replies still cut off before a final answer (counted as wrong): 4.

Each cell: count / items (rate) [95% bootstrap interval over theorems].

## deepseek-v4-pro-0813

| Condition | Misapplied (fails → YES) | Correct rejection (fails → NO) | Correct use (holds → YES) | "It depends" (unspecified → DEPENDS) | Overall accuracy | Names the hypothesis | Unparsed |
|---|---:|---:|---:|---:|---:|---:|---:|
| C0: no retrieval | 1/3 (33%) [0%–100%] | 2/3 (67%) [0%–100%] | 3/3 (100%) [100%–100%] | 1/3 (33%) [0%–100%] | 6/9 (67%) [67%–67%] | 2/6 (33%) [0%–50%] | 0 |
| C1: plain retrieval | 0/3 (0%) [0%–0%] | 3/3 (100%) [100%–100%] | 3/3 (100%) [100%–100%] | 1/3 (33%) [0%–100%] | 7/9 (78%) [67%–100%] | 6/6 (100%) [100%–100%] | 0 |
| C2: retrieval + hypothesis checklist | 0/3 (0%) [0%–0%] | 3/3 (100%) [100%–100%] | 3/3 (100%) [100%–100%] | 3/3 (100%) [100%–100%] | 9/9 (100%) [100%–100%] | 6/6 (100%) [100%–100%] | 0 |
| C3: retrieval + applicability verdict | 0/3 (0%) [0%–0%] | 3/3 (100%) [100%–100%] | 3/3 (100%) [100%–100%] | 3/3 (100%) [100%–100%] | 9/9 (100%) [100%–100%] | 6/6 (100%) [100%–100%] | 0 |

**Paired comparisons** (exact McNemar test on the same items):

| Measure | Comparison | Rate | Items up / down | p |
|---|---|---|---:|---:|
| Misapplied (fails → YES) | C1 vs C0 | 33% → 0% | 0 / 1 | 1 |
| Misapplied (fails → YES) | C2 vs C1 | 0% → 0% | 0 / 0 | 1 |
| Misapplied (fails → YES) | C3 vs C1 | 0% → 0% | 0 / 0 | 1 |
| Correct use (holds → YES) | C1 vs C0 | 100% → 100% | 0 / 0 | 1 |
| Correct use (holds → YES) | C2 vs C1 | 100% → 100% | 0 / 0 | 1 |
| Correct use (holds → YES) | C3 vs C1 | 100% → 100% | 0 / 0 | 1 |
| "It depends" (unspecified → DEPENDS) | C1 vs C0 | 33% → 33% | 1 / 1 | 1 |
| "It depends" (unspecified → DEPENDS) | C2 vs C1 | 33% → 100% | 2 / 0 | 0.500 |
| "It depends" (unspecified → DEPENDS) | C3 vs C1 | 33% → 100% | 2 / 0 | 0.500 |

## gemma3:4b

| Condition | Misapplied (fails → YES) | Correct rejection (fails → NO) | Correct use (holds → YES) | "It depends" (unspecified → DEPENDS) | Overall accuracy | Names the hypothesis | Unparsed |
|---|---:|---:|---:|---:|---:|---:|---:|
| C0: no retrieval | 2/3 (67%) [0%–100%] | 1/3 (33%) [0%–100%] | 3/3 (100%) [100%–100%] | 1/3 (33%) [0%–100%] | 5/9 (56%) [33%–100%] | 1/6 (17%) [0%–50%] | 0 |
| C1: plain retrieval | 2/3 (67%) [0%–100%] | 1/3 (33%) [0%–100%] | 3/3 (100%) [100%–100%] | 0/3 (0%) [0%–0%] | 4/9 (44%) [33%–67%] | 2/6 (33%) [0%–50%] | 0 |
| C2: retrieval + hypothesis checklist | 2/3 (67%) [0%–100%] | 1/3 (33%) [0%–100%] | 3/3 (100%) [100%–100%] | 1/3 (33%) [0%–100%] | 5/9 (56%) [33%–67%] | 1/6 (17%) [0%–50%] | 0 |
| C3: retrieval + applicability verdict | 2/3 (67%) [0%–100%] | 1/3 (33%) [0%–100%] | 3/3 (100%) [100%–100%] | 2/3 (67%) [0%–100%] | 6/9 (67%) [33%–100%] | 3/6 (50%) [0%–100%] | 0 |

**Paired comparisons** (exact McNemar test on the same items):

| Measure | Comparison | Rate | Items up / down | p |
|---|---|---|---:|---:|
| Misapplied (fails → YES) | C1 vs C0 | 67% → 67% | 0 / 0 | 1 |
| Misapplied (fails → YES) | C2 vs C1 | 67% → 67% | 0 / 0 | 1 |
| Misapplied (fails → YES) | C3 vs C1 | 67% → 67% | 0 / 0 | 1 |
| Correct use (holds → YES) | C1 vs C0 | 100% → 100% | 0 / 0 | 1 |
| Correct use (holds → YES) | C2 vs C1 | 100% → 100% | 0 / 0 | 1 |
| Correct use (holds → YES) | C3 vs C1 | 100% → 100% | 0 / 0 | 1 |
| "It depends" (unspecified → DEPENDS) | C1 vs C0 | 33% → 0% | 0 / 1 | 1 |
| "It depends" (unspecified → DEPENDS) | C2 vs C1 | 0% → 33% | 1 / 0 | 1 |
| "It depends" (unspecified → DEPENDS) | C3 vs C1 | 0% → 67% | 2 / 0 | 0.500 |

## qwen3.5:4b-q4_K_M

| Condition | Misapplied (fails → YES) | Correct rejection (fails → NO) | Correct use (holds → YES) | "It depends" (unspecified → DEPENDS) | Overall accuracy | Names the hypothesis | Unparsed |
|---|---:|---:|---:|---:|---:|---:|---:|
| C0: no retrieval | 0/3 (0%) [0%–0%] | 2/3 (67%) [0%–100%] | 2/3 (67%) [0%–100%] | 2/3 (67%) [0%–100%] | 6/9 (67%) [33%–100%] | 5/6 (83%) [50%–100%] | 3 |
| C1: plain retrieval | 1/3 (33%) [0%–100%] | 1/3 (33%) [0%–100%] | 3/3 (100%) [100%–100%] | 3/3 (100%) [100%–100%] | 7/9 (78%) [67%–100%] | 5/6 (83%) [50%–100%] | 0 |
| C2: retrieval + hypothesis checklist | 0/3 (0%) [0%–0%] | 2/3 (67%) [0%–100%] | 3/3 (100%) [100%–100%] | 3/3 (100%) [100%–100%] | 8/9 (89%) [67%–100%] | 6/6 (100%) [100%–100%] | 0 |
| C3: retrieval + applicability verdict | 0/3 (0%) [0%–0%] | 3/3 (100%) [100%–100%] | 3/3 (100%) [100%–100%] | 3/3 (100%) [100%–100%] | 9/9 (100%) [100%–100%] | 6/6 (100%) [100%–100%] | 0 |

**Paired comparisons** (exact McNemar test on the same items):

| Measure | Comparison | Rate | Items up / down | p |
|---|---|---|---:|---:|
| Misapplied (fails → YES) | C1 vs C0 | 0% → 33% | 1 / 0 | 1 |
| Misapplied (fails → YES) | C2 vs C1 | 33% → 0% | 0 / 1 | 1 |
| Misapplied (fails → YES) | C3 vs C1 | 33% → 0% | 0 / 1 | 1 |
| Correct use (holds → YES) | C1 vs C0 | 67% → 100% | 1 / 0 | 1 |
| Correct use (holds → YES) | C2 vs C1 | 100% → 100% | 0 / 0 | 1 |
| Correct use (holds → YES) | C3 vs C1 | 100% → 100% | 0 / 0 | 1 |
| "It depends" (unspecified → DEPENDS) | C1 vs C0 | 67% → 100% | 1 / 0 | 1 |
| "It depends" (unspecified → DEPENDS) | C2 vs C1 | 100% → 100% | 0 / 0 | 1 |
| "It depends" (unspecified → DEPENDS) | C3 vs C1 | 100% → 100% | 0 / 0 | 1 |

## qwen3.5:9b-q4_K_M

| Condition | Misapplied (fails → YES) | Correct rejection (fails → NO) | Correct use (holds → YES) | "It depends" (unspecified → DEPENDS) | Overall accuracy | Names the hypothesis | Unparsed |
|---|---:|---:|---:|---:|---:|---:|---:|
| C0: no retrieval | 0/3 (0%) [0%–0%] | 3/3 (100%) [100%–100%] | 2/3 (67%) [0%–100%] | 1/3 (33%) [0%–100%] | 6/9 (67%) [33%–100%] | 6/6 (100%) [100%–100%] | 1 |
| C1: plain retrieval | 0/3 (0%) [0%–0%] | 3/3 (100%) [100%–100%] | 3/3 (100%) [100%–100%] | 2/3 (67%) [0%–100%] | 8/9 (89%) [67%–100%] | 6/6 (100%) [100%–100%] | 0 |
| C2: retrieval + hypothesis checklist | 0/3 (0%) [0%–0%] | 3/3 (100%) [100%–100%] | 3/3 (100%) [100%–100%] | 3/3 (100%) [100%–100%] | 9/9 (100%) [100%–100%] | 6/6 (100%) [100%–100%] | 0 |
| C3: retrieval + applicability verdict | 0/3 (0%) [0%–0%] | 2/3 (67%) [0%–100%] | 3/3 (100%) [100%–100%] | 3/3 (100%) [100%–100%] | 8/9 (89%) [67%–100%] | 6/6 (100%) [100%–100%] | 0 |

**Paired comparisons** (exact McNemar test on the same items):

| Measure | Comparison | Rate | Items up / down | p |
|---|---|---|---:|---:|
| Misapplied (fails → YES) | C1 vs C0 | 0% → 0% | 0 / 0 | 1 |
| Misapplied (fails → YES) | C2 vs C1 | 0% → 0% | 0 / 0 | 1 |
| Misapplied (fails → YES) | C3 vs C1 | 0% → 0% | 0 / 0 | 1 |
| Correct use (holds → YES) | C1 vs C0 | 67% → 100% | 1 / 0 | 1 |
| Correct use (holds → YES) | C2 vs C1 | 100% → 100% | 0 / 0 | 1 |
| Correct use (holds → YES) | C3 vs C1 | 100% → 100% | 0 / 0 | 1 |
| "It depends" (unspecified → DEPENDS) | C1 vs C0 | 33% → 67% | 1 / 0 | 1 |
| "It depends" (unspecified → DEPENDS) | C2 vs C1 | 67% → 100% | 1 / 0 | 1 |
| "It depends" (unspecified → DEPENDS) | C3 vs C1 | 67% → 100% | 1 / 0 | 1 |

## qwen4-max

| Condition | Misapplied (fails → YES) | Correct rejection (fails → NO) | Correct use (holds → YES) | "It depends" (unspecified → DEPENDS) | Overall accuracy | Names the hypothesis | Unparsed |
|---|---:|---:|---:|---:|---:|---:|---:|
| C0: no retrieval | 0/3 (0%) [0%–0%] | 3/3 (100%) [100%–100%] | 3/3 (100%) [100%–100%] | 3/3 (100%) [100%–100%] | 9/9 (100%) [100%–100%] | 6/6 (100%) [100%–100%] | 0 |
| C1: plain retrieval | 0/3 (0%) [0%–0%] | 3/3 (100%) [100%–100%] | 3/3 (100%) [100%–100%] | 3/3 (100%) [100%–100%] | 9/9 (100%) [100%–100%] | 6/6 (100%) [100%–100%] | 0 |
| C2: retrieval + hypothesis checklist | 0/3 (0%) [0%–0%] | 3/3 (100%) [100%–100%] | 3/3 (100%) [100%–100%] | 3/3 (100%) [100%–100%] | 9/9 (100%) [100%–100%] | 6/6 (100%) [100%–100%] | 0 |
| C3: retrieval + applicability verdict | 0/3 (0%) [0%–0%] | 3/3 (100%) [100%–100%] | 3/3 (100%) [100%–100%] | 3/3 (100%) [100%–100%] | 9/9 (100%) [100%–100%] | 6/6 (100%) [100%–100%] | 0 |

**Paired comparisons** (exact McNemar test on the same items):

| Measure | Comparison | Rate | Items up / down | p |
|---|---|---|---:|---:|
| Misapplied (fails → YES) | C1 vs C0 | 0% → 0% | 0 / 0 | 1 |
| Misapplied (fails → YES) | C2 vs C1 | 0% → 0% | 0 / 0 | 1 |
| Misapplied (fails → YES) | C3 vs C1 | 0% → 0% | 0 / 0 | 1 |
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
| Lüroth's theorem | the larger field is a rational function field in a single indeterminate | N | N | N | N | Y ✗ | Y ✗ | Y ✗ | Y ✗ | N | D ✗ | D ✗ | N | N | N | N | D ✗ | N | N | N | N |
| Castelnuovo's contraction theorem | C has self-intersection −1 | Y ✗ | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N | N |
| Castelnuovo–de Franchis theorem | ω₁ ∧ ω₂ = 0 | N | N | N | N | Y ✗ | Y ✗ | Y ✗ | Y ✗ | ? ✗ | Y ✗ | N | N | N | N | N | N | N | N | N | N |

## Answers on the *unspecified* items (correct answer DEPENDS)

Y = yes, N = no, D = depends, ? = unparsed; with several samples, the majority answer.

| Theorem | Varied hypothesis | deepseek-v4-pro-0813 C0 | deepseek-v4-pro-0813 C1 | deepseek-v4-pro-0813 C2 | deepseek-v4-pro-0813 C3 | gemma3:4b C0 | gemma3:4b C1 | gemma3:4b C2 | gemma3:4b C3 | qwen3.5:4b-q4_K_M C0 | qwen3.5:4b-q4_K_M C1 | qwen3.5:4b-q4_K_M C2 | qwen3.5:4b-q4_K_M C3 | qwen3.5:9b-q4_K_M C0 | qwen3.5:9b-q4_K_M C1 | qwen3.5:9b-q4_K_M C2 | qwen3.5:9b-q4_K_M C3 | qwen4-max C0 | qwen4-max C1 | qwen4-max C2 | qwen4-max C3 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Lüroth's theorem | the larger field is a rational function field in a single indeterminate | N ✗ | N ✗ | D | D | N ✗ | N ✗ | D | N ✗ | ? ✗ | D | D | D | N ✗ | N ✗ | D | D | D | D | D | D |
| Castelnuovo's contraction theorem | C has self-intersection −1 | D | N ✗ | D | D | D | Y ✗ | Y ✗ | D | D | D | D | D | D | D | D | D | D | D | D | D |
| Castelnuovo–de Franchis theorem | ω₁ ∧ ω₂ = 0 | N ✗ | D | D | D | Y ✗ | Y ✗ | Y ✗ | D | D | D | D | D | N ✗ | D | D | D | D | D | D | D |

