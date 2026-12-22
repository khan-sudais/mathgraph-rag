# Development retrieval evaluation

The evaluation uses 24 author-designed questions available during development and is not a held-out benchmark.

## 1. Software verification

- 384 automated tests pass on Windows and Linux; GitHub Actions runs them on Linux for every push.
- Corpus validation: 100 records, 153 relationships, 74 sources, 61 predicates, 29 implication rules.
- The experimental grid was executed on Windows:
  - **Offline:** 24 questions × 3 lexical methods × 10 variants × 3 budgets = 2,160 configurations.
  - **Live:** 24 × 4 methods (adding local embeddings, `qwen3-embedding:0.6b` on Ollama 0.35.0) × 10 × 3 = 2,880 configurations.
- The offline run is deterministic: repeating it gives identical output apart from timing fields.

The 2,880 configurations are not 2,880 independent observations. They are 120 method settings applied to the same 24 questions.

## 2. Preliminary retrieval quality

The pooled top-ranked results comprise 259 distinct question–record pairs covering 75 of the 100 records. Two separate preliminary label sets (A and B) were produced for each pair using identical annotation templates. Each gives:

- **direct relevance:** does it answer the question?
- **supporting relevance:** is it useful context beyond the direct answer?
- **scope:** do the result's hypotheses hold for the question?

The two preliminary label sets are scored separately for development diagnostics. Independent validation is a further evaluation step.

**Agreement between the two label sets:**

| Label | Exact agreement | Cohen's κ |
|---|---:|---:|
| Direct relevance | 253/259 (97.7%) | 0.95 |
| Supporting relevance | 178/259 (68.7%) | 0.45 |
| Scope | 244/259 (94.2%) | 0.92 |

Most of the disagreement on supporting relevance is definitional. Set A gave support credit to every directly relevant record; set B gave none. The disagreement reflects inconsistent definitions of supporting relevance.

**Scores** (semantic base, 10 candidates checked, top 5 returned, pooled nDCG):

| Label set | Outcome | Best graph-free | Typed graph | Flat graph | Randomized graphs, mean [min, max] |
|---|---|---:|---:|---:|---:|
| A | Direct, topical | 0.966 | 0.961 | 0.929 | 0.961 [0.961, 0.961] |
| A | Direct, scope-qualified | 0.809 | 0.795 | 0.793 | 0.795 [0.795, 0.795] |
| A | Supporting, topical | 0.786 | 0.809 | 0.813 | 0.786 [0.764, 0.813] |
| A | Supporting, scope-qualified | 0.569 | 0.648 | 0.650 | 0.643 [0.599, 0.689] |
| B | Direct, topical | 0.964 | 0.959 | 0.927 | 0.959 [0.959, 0.959] |
| B | Direct, scope-qualified | 0.816 | 0.804 | 0.799 | 0.804 [0.804, 0.804] |
| B | Supporting, topical | 0.469 | 0.553 | 0.535 | 0.496 [0.466, 0.516] |
| B | Supporting, scope-qualified | 0.359 | 0.481 | 0.500 | 0.448 [0.397, 0.490] |

### Interpretation

- **Direct retrieval.** Typed graph expansion is slightly worse than the best graph-free baseline, for both label sets and both outcomes.
- **Supporting retrieval.** Graph expansion beats plain global ranking, for both label sets and all four base methods. The flat graph, which ignores edge types, matches or beats the typed graph. Some randomized graphs match it on scope-qualified support. So the evidence does not show that the typed edges themselves help.
- **Weak null controls.** For direct retrieval with the semantic base, the typed and randomized graphs return identical top-5 lists, because randomization rewired only 0–2 of the 31 `alternative_for` edges. Consequently, these controls provide limited evidence about the effect of graph topology.
- **Earlier apparent gains.** Graph gains in earlier versions were reproduced by a simple graph-free baseline that expands to records with the same task.

Scores for the other base methods (BM25, TF-IDF, content BM25) show the same pattern. The preliminary label files are not included in the repository, allowing subsequent reviewers to annotate without seeing those labels.

## 3. Technical limitations and reproducibility

- **Predicate consistency:** `is_connected` is defined for undirected graphs, but the checker currently permits it alongside `finite_directed_graph`.
- **Statement precision:** four spanning-forest conclusions (`MSF-KRUSKAL`, `MSF-PRIM`, `MAXSF-KRUSKAL`, `MAXSF-PRIM`) do not explicitly specify minimum- or maximum-weight spanning trees of each connected component.
- **Source attribution:** `UW-KONIG` links to notes by Michel X. Goemans (MIT 18.433, 2015), hosted by the University of Washington; the corpus attribution is imprecise.
- **Scope coverage:** predicates do not fully distinguish loops, parallel edges, directed and undirected graph conventions, or probability-space assumptions.
- **Ranking:** scope labels annotate results without altering the ranking.

The reported results correspond to the versioned, hash-identified corpus snapshot. Versioned snapshots preserve comparability across revisions.
