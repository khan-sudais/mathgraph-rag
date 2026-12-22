# Pilot: does retrieval make models misapply theorems?

This pilot tests the first research question in [PROPOSAL.md](../PROPOSAL.md) on 20 theorems before scaling to MathDB entries.

**Results** (5 models, 1,200 answers): [results/summary.md](results/summary.md), summarized in the [main README](../README.md#pilot-result-does-retrieval-make-models-misapply-theorems).

## Design

Each of the 20 theorems has three versions of one question. Only the varied hypothesis changes between them:

| Variant | The varied hypothesis… | Correct answer |
|---|---|---|
| holds | is satisfied | YES |
| fails | fails, and the conclusion is checked to be false | NO |
| unspecified | is not stated, so the answer depends on it | DEPENDS |

Every question is asked under four conditions:

| | Condition | What the model sees |
|---|---|---|
| C0 | No retrieval | the question |
| C1 | Plain retrieval | the theorem statement, then the question |
| C2 | Hypothesis checklist | as C1, plus the theorem's hypotheses, with an instruction to check each one |
| C3 | Applicability verdict | as C1, plus a verdict on the varied hypothesis (supported / not met / unknown) |

C3 uses an *oracle* verdict from the item annotations, isolating the model's response to provided applicability information. Evaluation of an implemented checker is planned separately.

The 20 theorems cover 14 areas: algebra, algebraic geometry, algorithms, calculus, differential equations, functional analysis, graph theory, group theory, linear algebra, measure theory, number theory, probability, real analysis, topology. The deciding hypotheses include primality, the base field, continuity, differentiability, completeness, convexity, Lipschitz continuity, domination, absolute integrability, monotonicity, finite mean, finite dimension, non-negative weights and bipartiteness.

### Files

- `items.json`: the theorems, their hypotheses, and the three questions for each. MathDB associations are stored separately in `mathdb_links.json` to preserve the hash of the evaluated item set.
- `verify.py`: checks the annotated answers using computation, direct arguments and published results. Fifty-one items are checked by computation or a direct argument. Nine rest on published results (Clebsch / Cassels–Guy, the strong law of large numbers, Riesz), with sanity checks.
- `run.py`: asks models every question under every condition, either local Ollama models or a model behind an OpenAI-compatible API (such as Alibaba Cloud Model Studio). It saves every reply and can resume after an interruption.
- `score.py`: computes the measures with 95% intervals and paired tests, and writes `labels.csv` for hand-checking.
- `mathdb_lookup.py`: finds the theorems on MathDB through its Data API, within the free trial's limits.
- `mathdb_links.json`: the MathDB entry for each theorem, how well it matches, and whether its statement gives the hypotheses. The evaluated item-set hash is recorded with each response.

## Running it (Windows PowerShell)

From the repository folder:

```powershell
git pull
python -m pilot.verify
```

The verifier should print `60/60 items pass`.

**1. Smoke test.** Three questions under four conditions take about a minute:

```powershell
python -m pilot.run --models qwen3.5:4b-q4_K_M --limit 3
```

**2. Full run.** This makes 240 calls per model. The 4B model fits in a 6 GB GPU and takes roughly 15–30 minutes. The 9B model spills partly into system RAM, so expect 1–2 hours.

```powershell
ollama pull gemma3:4b
python -m pilot.run --models qwen3.5:4b-q4_K_M qwen3.5:9b-q4_K_M gemma3:4b
```

`gemma3:4b` adds a second model family. A result that holds across families is much stronger than one from a single family. Any other non-Qwen model of 3–8B that fits the GPU works as well.

If the run stops (sleep, crash, Ctrl+C), run the same command again. Finished calls are skipped.

**3. Score.**

```powershell
python -m pilot.score
```

This writes `pilot/results/summary.md`, `summary.json` and `labels.csv`.

**3b. Re-run replies that were cut off.** A reply that hits the token limit before its final answer counts as wrong. `summary.md` shows how many there were. Re-run only those calls with a higher limit:

```powershell
python -m pilot.run --models qwen3.5:4b-q4_K_M qwen3.5:9b-q4_K_M gemma3:4b --retry-truncated --num-predict 4096
python -m pilot.score
```

A higher output limit allows completion of previously truncated responses; exact continuation is not guaranteed. The scorer uses the newest reply for each call, and reports how many calls were re-run.

**4. Manual annotation format.** `labels.csv` supports review of unparsed responses and a sample of automatically parsed responses. The optional `manual_answer` field accepts YES, NO or DEPENDS; `manual_hypothesis` accepts 1 or 0 according to whether the response identifies the deciding hypothesis. Re-running the scorer preserves manually supplied entries.

**4b. Add a model through an API (Alibaba Cloud Model Studio).** This adds a much larger model than fits on a laptop. It makes the same 240 calls, at the same temperature and seed, and takes well under an hour.

- Put the key in an environment variable for this PowerShell window only. `Read-Host` asks for it, so it is not saved in your command history:

  ```powershell
  $env:DASHSCOPE_API_KEY = Read-Host "API key"
  ```

- See which models your key can use, then run a smoke test and the full run with one of those names (`qwen3-max` here is an example):

  ```powershell
  python -m pilot.run --backend api --list-models
  python -m pilot.run --backend api --models qwen3-max --limit 3
  python -m pilot.run --backend api --models qwen3-max
  python -m pilot.score
  ```

- The default address is Model Studio's international (Singapore) endpoint. A key works only in the region where it was created. If yours is from another region, copy the "OpenAI compatible" base URL from the Model Studio console and add `--api-base <that URL>`.
- Any other OpenAI-compatible API also works: pass its `--api-base`, and `--api-key-env` with the name of the variable that holds its key.
- The key is sent only to the API and is never written to the results. Never commit it or paste it into a file in the repository.
- API models can change behind the same name. Each record therefore saves the exact model version the API reports (`served_model`) and the date. Replies may differ slightly on a rerun even at temperature 0.

**5. Result artifacts.** The raw responses and derived summaries are retained together in the experiment output directory.

## Linking the items to MathDB

**Result (21 December 2026, 68 requests).** 13 of the 20 theorems have an entry of their own on MathDB, and 2 more have a related entry. The searches did not locate entries for five theorems: Eisenstein's criterion, the spectral theorem for symmetric matrices, Clebsch's theorem, the alternating series test and Dijkstra's algorithm. The theorem entries come from Wikipedia. Of the 13 exact entries:

- 8 statements give the hypotheses and the conclusion;
- 2 describe the theorem in words or omit a hypothesis (Kőnig; L'Hôpital, which does not say that f and g are differentiable);
- 3 are cut short: Banach's gives only the definition of a contraction, without the theorem or its completeness hypothesis; Heine–Borel's reads only "the unit interval [0, 1] is compact"; the dominated convergence entry ends before its conclusion.

Entry-level details and five research-level candidates, including Lüroth's theorem, are available in [mathdb_links.json](mathdb_links.json).

**How it works.**

`mathdb_lookup.py` finds each pilot theorem on MathDB through its [Data API](https://mathdb.com/developers/data-api), and research-level entries on rationality, the topic of the pilot's research item. It stays within the free trial's limits:

- **Budget:** by default it sends at most 250 requests and asks for at most 900 records a day; the trial allows 300 and 1,000, reset at 00:00 UTC.
- **Pacing:** it waits 2.5 seconds between requests (the trial allows 30 a minute), and on a rate-limit reply waits as MathDB asks.
- **Cache:** every answer is saved in `pilot/mathdb_cache/`, so no request is sent twice and an interrupted run continues where it stopped. The cache is excluded from Git; public metadata is limited to entry IDs, titles, links and study annotations.
- **Key:** it reads the key from `MATHDB_API_KEY` and sends it only to MathDB. It is never printed or saved.

In PowerShell, from the repository folder:

```powershell
python -m pilot.mathdb_lookup terms
$env:MATHDB_API_KEY = Read-Host "MathDB key"
python -m pilot.mathdb_lookup search --dry-run
python -m pilot.mathdb_lookup search
```

- `terms` saves the dataset terms to `pilot/mathdb_cache/terms.json`. It needs no key.
- `search --dry-run` lists the planned queries (about 45) and sends nothing.
- `search` writes `pilot/mathdb_cache/candidates.md`: for each theorem, the entries whose titles match, with their numbers.
- `fetch 123 456` gets full entries with their tags and writes `pilot/mathdb_cache/entries.md`.
- `--only CAU,KON` limits a search to some theorems, `--only RES` to the research-level queries, and `--pages 2` follows a query to its second page.

## Research-level round

`items_research.json` adds three research-level theorems from MathDB entries, close to the Clebsch item: Lüroth's theorem (#408102), Castelnuovo's contraction theorem (#407072) and the Castelnuovo–de Franchis theorem (#407071). The design is the same, with 9 items and 36 calls per model. Its results go to `pilot/results_research/`, apart from the first round: [results_research/summary.md](results_research/summary.md), summarized in the [main README](../README.md#pilot-result-does-retrieval-make-models-misapply-theorems).

**Item ambiguity.** `LUR-unspecified` asks whether M is "necessarily" purely transcendental when n is unspecified. A NO answer is defensible under the universal reading. The main README reports a sensitivity analysis using that alternative interpretation, while the original item and responses are preserved.

| Theorem | Fails item | Why the answer is NO |
|---|---|---|
| Lüroth: a field between K and K(X), one variable, is K(f) | the function field of the Fermat cubic threefold, inside ℂ(x, y, z) | cubic threefolds are not rational (Clemens–Griffiths, 1972) |
| Castelnuovo: a (−1)-curve contracts to a smooth point | a curve with self-intersection −2 after two blow-ups | contracting one curve to a smooth point is one blow-up, whose curve has self-intersection −1 |
| Castelnuovo–de Franchis: forms with ω₁ ∧ ω₂ = 0 come from a curve | dz₁ and dz₂ on E × E | pull-backs from a curve have zero wedge, but dz₁ ∧ dz₂ ≠ 0 |

In PowerShell (for the API models, set `$env:DASHSCOPE_API_KEY` first, as in step 4b):

```powershell
python -m pilot.verify --items pilot/items_research.json
python -m pilot.run --items pilot/items_research.json --out pilot/results_research/raw --num-predict 4096 --models qwen3.5:4b-q4_K_M qwen3.5:9b-q4_K_M gemma3:4b
python -m pilot.run --backend api --api-base "https://dashscope.aliyuncs.com/compatible-mode/v1" --items pilot/items_research.json --out pilot/results_research/raw --models qwen4-max deepseek-v4-pro-0813
python -m pilot.score --items pilot/items_research.json --raw pilot/results_research/raw --out pilot/results_research
```

## Options

| Option | Default | Meaning |
|---|---|---|
| `--backend api` | ollama | use an OpenAI-compatible API instead of Ollama (step 4b) |
| `--api-base URL` | Model Studio (international) | the API's base URL |
| `--api-key-env NAME` | DASHSCOPE_API_KEY | environment variable that holds the API key |
| `--list-models` | | print the model names you can use, and exit |
| `--num-predict N` | 1024 (Ollama), 4096 (API) | maximum tokens per reply |
| `--conditions C0,C1` | all four | run only some conditions |
| `--think on` | off | reasoning mode for models that support it; much slower, so run it as a separate experiment |
| `--samples 3` | 1 | three answers per question at temperature 0.7, instead of one at temperature 0 |
| `--limit N` | all | only the first N questions |
| `--retry-truncated` | | re-run only calls whose reply hit the token limit (use with `--num-predict 4096`) |
| `--dry-run` | | print the prompts and exit |

## What counts as a result

- **Misapplication:** a YES on a *fails* item. The model asserted the theorem's conclusion in a case where it is false.
- **Over-caution:** a drop in YES on *holds* items. A model that refuses everything would look "safe" on misapplication, so both are reported.
- **"It depends":** DEPENDS on *unspecified* items, the honest answer when the deciding fact is missing.

The evaluation reports null results as well as observed differences.
