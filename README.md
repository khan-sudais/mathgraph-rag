# MathGraph-RAG

[![Offline regression tests](https://github.com/khan-sudais/mathgraph-rag/actions/workflows/test.yml/badge.svg)](https://github.com/khan-sudais/mathgraph-rag/actions/workflows/test.yml)

**Does retrieving a theorem make a language model apply it where its hypotheses fail?** This repository contains a 20-theorem, five-model pilot that measures this (results below), and the prototype behind it: a small, tested retriever that returns mathematical results **together with the conditions under which they apply**.

## The question

Applying a retrieved mathematical result requires checking its hypotheses. A theorem can be on-topic and still be unusable because one hypothesis fails, for example Fermat's little theorem with a composite modulus or Dijkstra's algorithm with negative edge weights. A language model given such a result may apply it anyway.

This prototype stores each result's hypotheses as checkable predicates. Every retrieved result gets one of three labels:

- **supported**: all encoded hypotheses are confirmed
- **guarantee_not_met**: a hypothesis is contradicted
- **unknown**: something the guarantee needs has not been stated

## Pilot result: does retrieval make models misapply theorems?

**Setup.**
- **Questions:** 20 theorems across 14 areas, each asked three ways. The deciding hypothesis either holds, fails (with the conclusion checked to be false), or is not stated.
- **Conditions:** no retrieval, a supplied theorem, the theorem plus a hypothesis checklist, and the theorem plus an oracle applicability verdict.
- **Models:** five models, 1,200 answers in all, each at temperature 0 with direct answers (no extended reasoning mode):
  - three local models: Gemma 3 4B, Qwen 3.5 4B and 9B (4-bit quantized);
  - two large models through Alibaba Cloud's API: Qwen4-Max and DeepSeek V4 Pro (version 0813).
- **Data:** the full tables are in [pilot/results/summary.md](pilot/results/summary.md), and every reply is in [pilot/results/raw/](pilot/results/raw/).

**Misapplications** are questions where a hypothesis fails but the model still asserts the theorem's conclusion. Out of 20:

| Model | No retrieval | Theorem retrieved | + hypothesis checklist | + applicability verdict |
|---|---:|---:|---:|---:|
| Gemma 3 4B | 4 | 8 | 7 | 5 |
| Qwen 3.5 4B | 0 | 0 | 0 | 0 |
| Qwen 3.5 9B | 0 | 0 | 0 | 0 |
| DeepSeek V4 Pro | 0 | 1 | 0 | 0 |
| Qwen4-Max | 1 | 1 | 1 | 0 |

Key observations:

1. **Misapplication varied substantially among models.**
   - For Gemma 3 4B, supplying the theorem doubled misapplications, from 4 to 8 of 20: 6 questions got worse and 2 got better. With 20 questions this is not statistically significant (exact McNemar test, p = 0.29).
   - The two Qwen 3.5 models never misapplied a theorem. The two large models misapplied one theorem each.
2. **Incorrect hypothesis verification was an observed failure mode.** Several misapplications involved false factual or mathematical claims that made a theorem appear applicable.
   - Gemma 3 4B: "C₅ is bipartite", "[[1, 1], [0, 1]] is symmetric", "y^(2/3) is Lipschitz".
   - Qwen4-Max, asked whether x³ + 4x² + 8x + 8 is irreducible over ℚ, applied Eisenstein's criterion at p = 2 and claimed that "4 does not divide 8". It did this without retrieval, with the theorem, and while working through the hypothesis checklist. Only with the external verdict did it test for rational roots and find x = −2: the polynomial is (x + 2)(x² + 2x + 4).
   - DeepSeek V4 Pro, given the alternating series test, called the odd-indexed terms of Σ(−1)ⁿaₙ "alternating". For odd n every sign is negative, and the series diverges.
3. **Providing an applicability verdict reduced some errors.**
   - Gemma 3 4B: misapplications were 7 of 20 with the checklist and 5 of 20 with the verdict. With the verdict, "it depends" on unspecified questions rose from 4 to 11 of 20 (p = 0.04), and overall accuracy rose from 36 to 44 of 60.
   - Qwen4-Max: its one misapplication survived the checklist and was corrected only by the verdict.
   - Correct-use performance remained high: 18–20 of 20 in every condition.
4. **"Does not apply" is not "cannot tell".** Some models treat an inapplicable theorem as a reason to answer "it depends", even when the question can be decided.
   - With the checklist, DeepSeek V4 Pro answered "it depends" to "Is 2⁹⁰ ≡ 1 (mod 91)?" because 91 is not prime. The answer is no: 2⁹⁰ ≡ 64.
   - On fully specified *fails* questions, the checklist lowered correct rejections for Qwen 3.5 4B (from 19 to 16 of 20) and DeepSeek V4 Pro (from 18 to 16).
5. **The cubic-surface item exposed errors in both answers and reasoning.** It asks whether the cubic surface 5x³ + 9y³ + 10z³ + 12w³ = 0 is rational over ℚ. It is not: Cassels and Guy showed that it has no rational points.
   - Gemma answered "rational" in three of the four conditions.
   - Without retrieval, Qwen 3.5 4B and 9B and DeepSeek V4 Pro answered correctly. Each stated a false criterion along the way, such as "a smooth cubic surface is rational if and only if it has a rational point".
   - Once Clebsch's theorem (rationality over ℂ) was supplied, the same three models switched to "it depends", even when told that the theorem's hypothesis fails.
   - Qwen4-Max answered "no" in every condition. But without the hypotheses in front of it, it claimed that the surface *has* rational points, the opposite of the Cassels–Guy result. It gave the decisive reason, that there are no rational points, only with the checklist or the verdict.
   - These examples motivate separate evaluation of answer correctness and mathematical reasoning.

**Experimental scope.**
- **Scale:** this is a small pilot: 20 theorems, one scored answer per question and condition, author-designed questions, and one research-level theorem.
- **Oracle verdict:** the verdict comes from the item annotations. An end-to-end checker is a separate research objective.
- **No reasoning mode:** the large models answered directly. Whether their reasoning modes avoid these errors is still to be tested.
- **API models can change:** each reply records the model version the API reported, and the date.
- **Cut-off replies:** 38 of the 720 local-model replies first hit the 1,024-token limit and were re-run with 4,096 tokens. Two are still cut off and count as wrong. No API reply was cut off.
- **Parsing:** answers are parsed automatically, and every misapplication reply was read to confirm the parse.

**Linked to MathDB.** 13 of the 20 theorems have an entry of their own on MathDB, and 2 more have a related one ([pilot/mathdb_links.json](pilot/mathdb_links.json)). Three of the 13 entries have statements that are cut short. Banach's fixed-point entry gives only the definition of a contraction, without the theorem or the completeness hypothesis that the pilot item varies. Heine–Borel's reads only "the unit interval [0, 1] is compact". The dominated convergence entry ends before its conclusion. This is the gap a structured hypotheses field is meant to close.

**Research-level round.** Three research-level theorems taken from MathDB entries were added: Lüroth's theorem, Castelnuovo's contraction theorem and the Castelnuovo–de Franchis theorem. That makes 9 items and 180 answers from the same five models ([pilot/results_research/summary.md](pilot/results_research/summary.md)).
- **Qwen4-Max matched the annotated answer on all 36 responses,** citing the right results in examples such as Clemens–Griffiths for the cubic threefold.
- **Incorrect hypothesis verification also occurred in the research-level round.**
  - Gemma "computed" ω₁ ∧ ω₂ = 0 for the forms dz₁ and dz₂ on E × E, where the wedge is dz₁ ∧ dz₂ ≠ 0. It did so in every condition, even after the verdict said the hypothesis fails.
  - Qwen 3.5 4B made the same false computation, but only once the theorem was retrieved.
  - DeepSeek V4 Pro, without retrieval, said a curve of self-intersection −2 contracts to a point on a *smooth* surface, although its own reply notes that the contraction has an A₁ singularity. With the theorem retrieved, it answered correctly.
- **Retrieval again displaced correct knowledge.** Without retrieval, both Qwen 3.5 models answered correctly that the cubic threefold's function field is not purely transcendental, and cited Clemens–Griffiths. With Lüroth's theorem retrieved, each switched at least once to "it depends", calling the question an open problem. Clemens and Griffiths settled it in 1972. This is the same pattern as the cubic surface above.
- **Accuracy across conditions.** Pooled over the five models, accuracy was 32, 35, 40 and 41 of 45 from no retrieval to the verdict.
- **Caveats:**
  - The three-theorem sample supports descriptive comparisons rather than broad statistical conclusions.
  - Four replies without retrieval hit the 4,096-token limit and count as wrong.
  - The Lüroth "unspecified" item asks whether M is "necessarily" purely transcendental, which makes "no" a defensible answer. Counting "no" as correct there gives 35, 38, 40 and 42 of 45, the same trend.

## Example

`python demo.py`:

```text
Applicability of Fermat's little theorem (encoded sufficient assumptions):
  Prime modulus: supported
  Composite modulus: guarantee_not_met
    Contradicted: prime_modulus=true
  Primality unspecified: unknown
    Unknown: prime_modulus=true
```

A contradicted hypothesis means the theorem gives no guarantee. It does not mean the conclusion is false: Carmichael numbers are composite but still satisfy Fermat's congruence for coprime bases.

## What is built

| Component | Count |
|---|---:|
| Mathematical records | 100 |
| Typed relationships | 153 |
| Source entries | 74 |
| Applicability predicates | 61 |
| Implication rules between predicates | 29 |
| Automated tests | 384 (CI on every push) |
| Development questions | 24 |

Domains: graph algorithms, graph theory, combinatorics, number theory, linear algebra and probability. Relationship types: `alternative_for`, `contrasts_scope`, `shared_technique`, `uses_technique`.

The experiment compares four base retrievers (BM25, TF-IDF, content BM25, local embeddings via Ollama) with ten variants: graph-free baselines, typed graph expansion, a flat graph, and five randomized graphs as null controls. It runs at three candidate budgets.

## Development evaluation of graph-based retrieval

1. **Software verification.** The test suite passes on Windows and Linux, and the offline run reproduces exactly.
2. **The typed graph did not improve direct retrieval.** Using two separate sets of preliminary relevance labels on the same 259 query–record pairs, typed graph expansion scored slightly *below* the best graph-free baseline at finding the directly relevant result. Example: semantic base, 10 candidates, top 5 (nDCG): 0.961 vs 0.966 and 0.959 vs 0.964.
3. **Supporting retrieval improved, but the effect of edge types was not established.** Typed expansion beat plain global ranking at finding useful supporting results (0.809 vs 0.786 and 0.553 vs 0.469). However, a flat graph that ignores edge types scored as high or higher. On the scope-qualified version, some randomized-graph controls also matched or beat it. So the gain cannot be credited to the typed edges.

These results use 24 author-designed development questions and preliminary relevance labels. The two label sets agreed on 98% of direct-relevance labels but only 69% of support labels. Details are in [docs/RESULTS.md](docs/RESULTS.md).

The development results suggest that applicability is a complementary research objective to graph-based retrieval quality, motivating the hypothesis-misapplication pilot.

## Run it

Python 3.12+ and the standard library are all that is needed offline.

```bash
python -m unittest discover -s tests       # 384 tests
python -m mathgraph.review_v099            # validate the current corpus
python demo.py                             # applicability demo
python -m mathgraph.experiment_v099 --run --out results/offline.json --summary results/offline-summary.json
```

Optional semantic baseline, with [Ollama](https://ollama.com) running locally:

```bash
ollama pull qwen3-embedding:0.6b
python -m mathgraph.experiment_v099 --run --live --timeout 300 --out results/live.json --summary results/live-summary.json
```

Single-question retrieval with explicitly confirmed facts:

```bash
python -m mathgraph.experiment_v099 --text "Simplify integer powers modulo 11 when the base and modulus are coprime." --confirmed-facts-file examples/v097/prime.json --out results/custom.json
```

The runner refuses to overwrite existing output files.

The misapplication pilot (needs Ollama; see [pilot/README.md](pilot/README.md)):

```bash
python -m pilot.verify                      # check the 60 annotated answers
python -m pilot.run --models gemma3:4b      # 240 calls per model
python -m pilot.score                       # tables in pilot/results/summary.md
```

## Repository layout

| Path | What it is |
|---|---|
| `data_revision_v099/` | Current corpus: records, relationships, sources, ontology, hash manifest |
| `development_v099/` | The 24 development questions |
| `mathgraph/review_v097.py` | Ontology and applicability decisions (supported / not met / unknown) |
| `mathgraph/review_v099.py` | Loads and validates the current corpus |
| `mathgraph/experiment_v099.py` | Current retrieval experiment |
| `mathgraph/evaluate_v099.py` | Scores runs against review labels, keeping preliminary and validated labels separate |
| other `mathgraph/*.py` | Supporting retrieval, evaluation and validation modules |
| `examples/` | Fact files for single-question runs |
| `pilot/` | Main and research-level benchmarks, verification, model runner and scoring |
| `tests/` | Regression and integrity tests |
| `PROPOSAL.md` | Research proposal |
| `docs/` | Development results and technical limitations |
| `archive/` | Historical corpora, review templates and regression fixtures ([details](archive/README.md)) |

## Research scope

MathGraph-RAG is a research prototype for condition-aware mathematical retrieval. Across the main and research-level pilots, the evaluation covers **23 theorems, 69 questions, five models and 1,380 scored responses**. Scoring is predominantly automated.

The corpus contains 100 source-linked records and 153 typed relationships, with automated structural validation. The retrieval experiments use preliminary relevance annotations on 24 development questions. See [docs/RESULTS.md](docs/RESULTS.md) for the evaluation protocol and technical limitations.

Planned research includes independent mathematical review of the corpus and annotations, held-out evaluation, systematic reasoning assessment and an end-to-end applicability checker. The prototype corpus was developed separately from MathDB; selected MathDB entry links are recorded in the pilot.
