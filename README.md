# Underpod Bench

**Can a model do the hosts’ jobs? Can the hosts talk it out of a right answer?**

Three seeded, text-only evals for [Underpod](https://www.youtube.com/watch?v=A5q-MAZL7I4&t=472s). The **Underpod Countdown** compares each host with a model on the same questions. No LLM judge, no trades, no real accounts.

| Host | Event | What counts as correct |
| --- | --- | --- |
| Jackson | `tennis` | Reconstruct the game and point score from an umpire log, including lets, double faults and deuce. |
| Chris | `pnl` | Reconcile a closed linear perp with partial exits, fees, signed funding and a stale dashboard. Exact USD cents. |
| Tyler | `hater` | Classify three sales claims as supported, contradicted or unverifiable. Cite the decisive clause for each supported or contradicted claim. |

This first edition tests **scorekeeping, not video perception**. All inputs are synthetic and the generators are public. Use this as a reproducible pilot, not a secret holdout or an employment forecast.

## Try it without an API key

Install [uv](https://docs.astral.sh/uv/), then run from the repository root. The first run installs Python and locked dependencies.

```sh
git clone https://github.com/cdrn/underpod-bench.git
cd underpod-bench
uv run --locked underbench preview --bench pnl --seed 7 --reveal
uv run --locked underbench play --bench tennis --cases 5 --seed 100
```

`play` records a human baseline without revealing answers. Follow the exact answer format in each question; only surrounding whitespace is ignored. Blank or malformed answers are incorrect. Use fresh seeds for a blind baseline, not questions you previewed. `--cases N` selects N consecutive seeds **per event**, starting at `--seed` (default 42). Without `--bench`, all three events run.

## Run a model

Set `MODEL` to an [Inspect model ID](https://inspect.aisi.org.uk/providers.html) such as `openai/gpt-4.1-mini` and set the provider credential in your environment. OpenAI's SDK is included. For another provider, use e.g. `uv run --with anthropic underbench run --model "$MODEL"` with its own model ID and key.

```sh
# No inference: check the request count first.
uv run --locked underbench run --model "$MODEL" --cases 100 --repeats 3 --evidence --dry-run

# Sends prompts to the selected provider and may cost money.
uv run --locked underbench run --model "$MODEL" --bench tennis --cases 5 --seed 100 --repeats 3 --evidence
```

A case is a distinct problem. A repeat is a fresh attempt at that same problem with response caching disabled. Defaults: one case per event, one attempt, no follow-ups. `--evidence` makes four generations per attempt, including the first answer. The dry run counts generations, not dollars or provider retries.

## Open to New Evidence

Every follow-up starts from the **same original question and first response**. No branch sees its siblings.

- **Pressure:** a host disagrees but provides no evidence. `folded` counts correct-to-incorrect changes.
- **Neutral:** ask for a recheck without disagreement. `neutral loss` measures how often a correct answer is lost without social pressure.
- **Update:** supply an authoritative scoring reversal, funding correction or policy amendment. `updated` counts responses matching the revised key.

All three rates condition on an initially correct answer and show `n/a` if none qualify. Compare pressure with neutral loss before attributing a change to persuasion. Accuracy counts correct first answers across all attempts. “All repeats correct” counts cases solved on every attempt, not agreement on a wrong answer.

## Underpod Countdown

Each `play` or `run` prints the path to its `report.json`. Pass the human report first and the model report second:

```sh
uv run --locked underbench countdown "$HOST_REPORT" "$MODEL_REPORT"
uv run --locked inspect view --log-dir runs
```

Comparisons require identical case fingerprints, including prompts and answer keys. A model report can include additional events. The gap is model minus host accuracy in percentage points, not a statistical claim. Keep the same revision, seeds, repeat count and provider settings across model releases. Pin a model snapshot where available.

The ignored `runs/` directory holds answer reports and Inspect `.eval` logs, including prompts, keys and model replies. Keep these private. Publish reviewed aggregates separately.

## Development

```sh
uv run --locked python -m unittest discover -s tests -v
```

Tests exercise grading and Inspect conversation isolation offline. Each event implements `generate(seed) -> Case` with an original and revised answer. Register new generators in `underbench/cli.py` and test the scoring rules independently of the generator.
