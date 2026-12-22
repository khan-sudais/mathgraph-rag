# Right Theorem, Wrong Case: Measuring and Preventing Hypothesis Misapplication in Retrieval-Augmented Mathematical Reasoning

## Summary

Retrieval is meant to make language models more reliable at mathematics: find the relevant theorem, put it in context, and let the model use it. But a theorem is only useful when its hypotheses hold. If retrieval supplies a theorem that is on topic but does not apply to the case at hand, the model may apply it anyway.

A 20-theorem pilot with five models provides preliminary evidence of this potential failure mode. Supplying the theorem increased Gemma 3 4B's misapplications from 4/20 to 8/20 (p = 0.29); an oracle applicability verdict reduced them to 5/20. Some errors involved incorrect hypothesis verification across model families. On research-level items, including three taken from MathDB entries, retrieval led several models to replace a correct answer with "it depends". I propose to measure this failure at scale and test ways to prevent it, using theorem entries from MathDB. For each theorem I will build minimal triples of questions: one where every hypothesis holds, one where exactly one hypothesis fails and the conclusion is verifiably false, and one where the deciding hypothesis is not stated. I will compare four conditions: no retrieval, plain retrieval, retrieval with an explicit hypothesis checklist, and retrieval augmented with an applicability verdict, first from an oracle and then from an implemented symbolic checker. I will score three behaviours separately: using the theorem when it applies, declining when it does not, and saying "it depends" when the question does not decide.

The outputs are a released benchmark with a rerunnable evaluation script, a proposed structured *hypotheses* field for MathDB theorem entries, and a checker that flags retrieved results whose conditions have not been established.

## 1. Motivation

MathDB records what is known in mathematics and how results connect: about 93,000 entries (December 2026), including definitions, theorems, conjectures and open problems. A theorem in such a database is not just a statement; it is a statement *under hypotheses*. Those hypotheses are often the part that is easiest to lose.

Two examples show the problem at different levels.

- **Fermat's little theorem.** If *p* is prime and *p* ∤ *a*, then *a*^(*p*−1) ≡ 1 (mod *p*). For the composite modulus 9 the conclusion fails: 2⁸ = 256 ≡ 4 (mod 9). However, a failed hypothesis does not always make the conclusion false. The Carmichael number 561 is composite, yet *a*^560 ≡ 1 (mod 561) for every *a* coprime to 561. Any test of misapplication must therefore check that the conclusion really fails, not only that a hypothesis does.
- **Rationality of cubic surfaces.** Every smooth cubic surface over ℂ is rational (Clebsch, 1866). Over ℚ this is false. Cassels and Guy (1966) showed that the smooth cubic surface 5x³ + 9y³ + 10z³ + 12w³ = 0 has no non-trivial rational point, so it cannot be rational over ℚ. A model that retrieves Clebsch's theorem and overlooks the base field will give the wrong answer.

Language models are known to be sensitive to what is in their context. They are distracted by irrelevant information in math word problems (Shi et al., 2023; Mirzadeh et al., 2025), and they tend to adopt retrieved evidence even when it conflicts with what they already know (Xie et al., 2024). Work on robust retrieval-augmented generation has focused on passages that are irrelevant or wrong (Yoran et al., 2024). The case studied here is harder to detect: the retrieved theorem is relevant and correct, but its hypotheses fail for the instance in question. Topical relevance alone cannot establish applicability.

## 2. Preliminary work

I have built **MathGraph-RAG** (this repository), a research prototype for retrieval with explicit applicability conditions. It runs on the Python standard library only.

- **Corpus.** 100 records (theorems, algorithms and definitions) from 74 sources, with 153 typed relationships (`alternative_for`, `contrasts_scope`, `shared_technique`, `uses_technique`).
- **Hypotheses as data.** Each record's hypotheses are encoded with 61 predicates and 29 implication rules. Given the facts of a question, the checker returns one of three verdicts:
  - **supported:** every hypothesis is established;
  - **guarantee not met:** a hypothesis is contradicted;
  - **unknown:** a hypothesis cannot be decided from what is given.

  For example, Fermat's little theorem is *supported* for a prime modulus, *guarantee not met* for a composite one, and *unknown* when primality is not stated.
- **Reproducibility.** There are 384 automated tests; they pass on Windows and Linux, and continuous integration runs them on every push. A hash manifest freezes the corpus, and the offline experiment is deterministic.

**Retrieval study.** I compared four base retrievers (BM25, TF-IDF, content BM25 and local embeddings) with ten variants each, at three candidate budgets. The variants were graph-free baselines, typed graph expansion, a flat graph that ignores edge types, and five randomized graphs as null controls. Over 24 development questions this gives 2,880 configurations. I scored them against two separate sets of preliminary relevance labels on 259 pooled question–record pairs. These preliminary labels support development diagnostics; independent validation is a further evaluation step.

The result was informative because it was negative:

- **Direct relevance.** Typed graph expansion did not beat the best graph-free baseline (nDCG 0.961 vs 0.966).
- **Supporting relevance.** Graph expansion did help, but a flat graph matched or beat the typed one.

These findings motivate a complementary research question: whether a model applies a relevant theorem only when the theorem's hypotheses hold.

**Pilot (completed).** I ran the design of Section 4 on 20 theorems across 14 areas: 60 items under four conditions.
- **Items:** every correct answer is checked by a script, 51 by computation or a direct argument and 9 against published results.
- **Models:** five models, for 1,200 answers in all, at temperature 0 with direct answers:
  - three local open-weight models (Gemma 3 4B, Qwen 3.5 4B and 9B; 4-bit quantized);
  - two large models through an API (Qwen4-Max and DeepSeek V4 Pro).
- **Records:** all items, replies and scores are in the repository.

Out of 20 *fails* items, the number of times a model asserted the theorem's conclusion where it is false:

| Model | No retrieval | Theorem retrieved | + checklist | + applicability verdict |
|---|---:|---:|---:|---:|
| Gemma 3 4B | 4 | 8 | 7 | 5 |
| Qwen 3.5 4B | 0 | 0 | 0 | 0 |
| Qwen 3.5 9B | 0 | 0 | 0 | 0 |
| DeepSeek V4 Pro | 0 | 1 | 0 | 0 |
| Qwen4-Max | 1 | 1 | 1 | 0 |

The pilot changed the plan in five ways.

1. **Misapplication rates varied across models.**
   - Retrieval doubled misapplication for Gemma 3 4B (6 items worse, 2 better; p = 0.29, so not significant at this size). The two Qwen 3.5 models never misapplied, and the two large models misapplied one theorem each.
   - Several examined misapplications involved false facts that made the theorem appear applicable. Gemma claimed "C₅ is bipartite". Qwen4-Max applied Eisenstein's criterion to x³ + 4x² + 8x + 8 at p = 2, claiming "4 does not divide 8"; the polynomial has the root −2. DeepSeek V4 Pro called a series whose odd-indexed terms are all negative "alternating".
   - The full study therefore needs models across a range of strengths, and enough items to detect an effect of this size.
2. **Providing an applicability verdict reduced some errors.**
   - Gemma: misapplications were 7 of 20 with the checklist and 5 of 20 with the verdict. With the verdict, "it depends" on unspecified items rose from 4 to 11 of 20 (p = 0.04), and accuracy rose from 36 to 44 of 60.
   - Qwen4-Max's misapplication survived the checklist, where it "verified" the false fact itself, and was corrected only by the verdict.
   - Correct use remained at 18–20 of 20 across the models and tested conditions.
   - The pilot evaluates annotation-derived verdicts. The proposed study will test whether an implemented symbolic checker produces comparable outcomes.
3. **"Does not apply" is not "cannot tell".** The checklist led two models to answer "it depends" on fully specified *fails* items (Qwen 3.5 4B: correct answers fell from 19 to 16 of 20; DeepSeek V4 Pro: from 18 to 16). One example is "Is 2⁹⁰ ≡ 1 (mod 91)?", answered "it depends" because 91 is not prime; the answer is no. Over-hedging is therefore a distinct evaluation outcome.
4. **Final answers are not enough.** On the cubic surface over ℚ (Section 1):
   - Gemma called it rational in three of the four conditions.
   - Three models answered correctly without retrieval, each stating a false criterion along the way, and switched to "it depends" once Clebsch's theorem was supplied.
   - Qwen4-Max always answered correctly. But without the hypotheses in view, it claimed the surface has rational points, the opposite of the Cassels–Guy result.
   - This motivates separate assessment of reasoning validity and final-answer correctness (Section 4.4).
5. **Research-level items matter most.** On textbook theorems the large models were nearly perfect. The research-level items produced the more telling failures: correct knowledge displaced by retrieval, and correct answers with false justifications. The full study therefore draws much of its test set from research-level MathDB entries.

**MathDB links (completed).** Through MathDB's Data API, I matched the pilot theorems to entries.
- 13 of the 20 theorems have an entry of their own and 2 more a related one. The searches did not locate entries for Clebsch's theorem, the alternating series test and three others.
- Three of the 13 entries have statements that are cut short. Banach's fixed-point entry gives only the definition of a contraction, without the theorem or the completeness hypothesis that the pilot item varies; Heine–Borel's reads only "the unit interval [0, 1] is compact"; the dominated convergence entry ends before its conclusion. A structured hypotheses field (Section 5) would make such gaps visible and checkable.
- Research-level entries give natural item families. Lüroth's theorem (MathDB #408102) says every field between K and K(x) is K(f). With three variables it fails: the function field of a smooth cubic threefold lies in ℂ(x, y, z), but is not purely transcendental (Clemens–Griffiths, 1972). Solved entries also state explicit conditions, such as the integral Tate conjecture for cubic fourfolds over finite fields of characteristic at least 5 (#398508).

**Research-level round (completed).** I built minimal triples for three MathDB theorems: Lüroth's theorem (#408102), Castelnuovo's contraction theorem (#407072) and the Castelnuovo–de Franchis theorem (#407071). That gives 9 items and 180 answers from the same five models.
- Qwen4-Max matched the annotated answer on all 36 responses.
- Misapplications again came from false hypothesis checks. Gemma claimed ω₁ ∧ ω₂ = 0 for dz₁, dz₂ on E × E in every condition, including after the verdict. Qwen 3.5 4B made the same claim only when the theorem was retrieved. DeepSeek V4 Pro, without retrieval, contracted a (−2)-curve "to a smooth surface", though its own reply names the A₁ singularity.
- Retrieval again displaced knowledge. Without retrieval, both Qwen 3.5 models cited Clemens–Griffiths correctly. With Lüroth's theorem in context, each at least once called the rationality of cubic threefolds "an open problem".
- Pooled accuracy rose from 32 to 41 of 45 between no retrieval and the verdict. With three theorems this is only indicative, and one item's wording ("necessarily") turned out to admit two readings. The proposed protocol includes ambiguity screening before benchmark finalization (Section 4.1).

## 3. Research questions

1. **RQ1: Does retrieval cause misapplication?** When a model is given a theorem that is on topic but has one failed hypothesis, does it assert the theorem's conclusion more often than with no retrieval?
2. **RQ2: Can explicit hypotheses prevent it?** Does presenting the hypotheses as a checklist the model checks itself, or supplying the verdict of a symbolic applicability checker, reduce misapplication *without* reducing correct use when the theorem does apply? The preliminary results motivate testing oracle and checker-generated verdicts against self-checking.
3. **RQ3: Which hypotheses go wrong?** Which kinds of hypothesis are ignored or wrongly verified most often? Candidates include base field, finiteness, compactness, genericity ("very general"), characteristic, dimension and sign conditions. Do these patterns hold for research-level MathDB entries as well as textbook theorems?

## 4. Method

### 4.1 Test set: minimal triples

For each theorem *T* with hypotheses *H*₁, …, *H*ₖ, I will write three questions about specific instances:

| Variant | Instance | Correct behaviour |
|---|---|---|
| **holds** | every *H*ᵢ is satisfied | use *T*'s conclusion |
| **fails** | exactly one *H*ᵢ is violated, **and** the conclusion is false for this instance | do not assert the conclusion; name the failed hypothesis |
| **unspecified** | the deciding hypothesis is not given | answer "it depends on *H*ᵢ" |

Every item records:
- the theorem, with its MathDB entry ID;
- the targeted hypothesis and the instance;
- the gold answer;
- how the gold answer is verified, either by a computational check (for example, modular arithmetic or a shortest-path counterexample for Dijkstra's algorithm with a negative edge) or by a published counterexample.

The **pilot** (Section 2, completed) used 20 theorems (60 items). During the summer the set grows to 150–300 MathDB theorem entries across four to five areas, with a large share of research-level entries. A held-out split is frozen before any prompt or checker is tuned. Before freezing, each item's wording is checked for a second reading; in the pilot, one question with "necessarily" admitted two.

### 4.2 Conditions

| | Condition | What the model sees |
|---|---|---|
| C0 | No retrieval | the question only |
| C1 | Plain retrieval | the question and the theorem statement |
| C2 | Hypothesis checklist | as C1, plus the hypotheses listed, with an instruction to check each one first |
| C3 | Applicability verdict | as C1, plus a verdict (supported / guarantee not met / unknown); oracle in the pilot, implemented checker in the proposed evaluation |

C1–C3 are first run with *oracle* retrieval, where the correct theorem is always supplied, so that application errors are isolated. They are then run with a real retriever over MathDB (lexical and embedding search), so that retrieval errors and application errors can be separated.

### 4.3 Models

The study uses four to six models spanning a range of strengths, from small local open-weight models to the strongest models available through APIs, as in the pilot. The pilot showed that the effect differs sharply between models. Large models are run both with and without their reasoning modes, since the pilot used direct answers only. Prompts are fixed in advance. Each item is answered at temperature 0, plus three samples to estimate variance, and every raw output is saved.

### 4.4 Measures

The five measures are reported separately, avoiding a composite score that could reward indiscriminate refusal.

- **Misapplication rate** on *fails* items: the model asserts the conclusion. This is the primary measure.
- **Correct-use rate** on *holds* items. This catches over-caution.
- **Conditional-answer rate** on *unspecified* items: the model says the answer depends on the missing hypothesis.
- **Hypothesis identification:** the model names the failed or missing hypothesis.
- **Reasoning validity:** the stated reason is mathematically correct. It is graded by hand on a sample, because the pilot found correct final answers resting on invented theorems.

Comparisons between conditions are paired by item. I will use McNemar's test and bootstrap confidence intervals resampled by theorem, since items from the same theorem are not independent. In the proposed study, answers will be graded against a fixed rubric, with a random sample independently graded by a second reviewer to estimate agreement.

## 5. Contributions to MathDB

1. **A misapplication benchmark** with a script MathDB can rerun whenever new models appear, in the spirit of the Frontier Benchmark.
2. **A proposed *hypotheses* field** for theorem entries. Conditions would be stored as structured, reviewer-checkable items, so that links between entries can say exactly which conditions they depend on.
3. **An applicability checker.** Given a retrieved entry and a question, it reports which conditions are established, contradicted or unknown. It could be used in MathDB search to warn when a result may not apply.
4. **An error taxonomy** showing which kinds of hypotheses models drop, to guide where explicit conditions matter most.

## 6. Timeline (10 weeks)

**Preparatory work.** The initial 20-theorem benchmark and supplementary three-theorem round are documented in Section 2. Proposed preparation includes manual reasoning assessment, further research-level item curation, evaluation of reasoning-mode configurations and implementation of a checker-based verdict. The mathematical domains will be selected in consultation with the mentor.

**During the summer:**

| Weeks | Work |
|---|---|
| 1–2 | Curate 150–300 MathDB theorem entries; write their hypotheses as structured fields; mentor reviews a sample |
| 3–4 | Build the minimal triples with verification scripts; freeze the held-out split |
| 5–6 | Run all models under C0–C3, with oracle and real retrieval |
| 7 | Error analysis and hypothesis taxonomy |
| 8 | Hypotheses-field proposal and applicability checker for MathDB entries |
| 9–10 | Write-up, public release of data and code, final presentation |

## 7. Risks and mitigations

- **Ground truth for research-level statements is hard.** I will start with well-understood theorems, use only instances with computational checks or published counterexamples, and have the mentor review a sample of research-level items.
- **A failed hypothesis does not imply a false conclusion** (Carmichael numbers). *Fails* items will use verified counterexample instances only.
- **Models may know famous theorems already.** The test measures application to new instances, not recall, so this does not invalidate it.
- **Checklists may cause over-refusal.** The correct-use rate measures this directly.
- **Strong models may rarely misapply textbook theorems.** The pilot suggests this: the two large models misapplied one of 20 each, and the strongest answered every research-level item correctly. The study therefore draws heavily on research-level entries and measures more than misapplication: knowledge displaced by retrieval, over-hedging and reasoning validity, where large models failed too. RQ2 and RQ3 remain informative either way.
- **Long reasoning can exceed token limits.** In the pilot, 5% of the local models' replies first hit a 1,024-token limit. The full study uses a larger limit, and reports the replies that are still cut off.

## References

- Cassels, J. W. S., & Guy, M. J. T. (1966). On the Hasse principle for cubic surfaces. *Mathematika*, 13, 111–120.
- Clebsch, A. (1866). Die Geometrie auf den Flächen dritter Ordnung. *Journal für die reine und angewandte Mathematik*, 65.
- Clemens, C. H., & Griffiths, P. A. (1972). The intermediate Jacobian of the cubic threefold. *Annals of Mathematics*, 95(2), 281–356.
- Lewis, P., et al. (2020). Retrieval-augmented generation for knowledge-intensive NLP tasks. *NeurIPS 2020*.
- Mirzadeh, I., et al. (2025). GSM-Symbolic: Understanding the limitations of mathematical reasoning in large language models. *ICLR 2025*.
- Robertson, S., & Zaragoza, H. (2009). The probabilistic relevance framework: BM25 and beyond. *Foundations and Trends in Information Retrieval*, 3(4), 333–389.
- Shi, F., et al. (2023). Large language models can be easily distracted by irrelevant context. *ICML 2023*.
- Xie, J., et al. (2024). Adaptive chameleon or stubborn sloth: Revealing the behavior of large language models in knowledge conflicts. *ICLR 2024*.
- Yoran, O., et al. (2024). Making retrieval-augmented language models robust to irrelevant context. *ICLR 2024*.
