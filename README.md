# Underpod Bench

![Latest Underpod Bench scores: first answers by host and responses to pressure, neutral rechecks and corrections](results/scoreboard.svg)

[Score data](results/latest.json) · [How to read the results](#how-to-read-the-results) · [Play a round](#play-a-round) · [Run a model](#run-a-model)

**Latest pilot:** 52 of 72 first answers were right. Of the 13 correct answers we challenged, **8 flipped to wrong under pressure, versus 0 on a neutral recheck**. With a real correction, 12 switched to the new right answer.

**Can a model beat the [Underpod hosts](https://www.youtube.com/watch?v=A5q-MAZL7I4&t=472s) at their own games? Can they talk it out of a right answer?** Each host gets one event. A program computes the answer from the rules. No model grades another model.

| Host | Event | The level 3 decision |
| --- | --- | --- |
| Jackson | [TennisBench](underbench/tennis_pro.py) | Recover every possible history of a damaged point log. You have two video reviews. Which gap do you check first, and which next depending on what you saw? |
| Chris | [PnLBench](underbench/pnl_pro.py) | More collateral can unlock a losing trade. Find every safe deposit under two funding schedules and pick the best worst-case payout, net of the deposit. |
| Tyler | [HaterBench](underbench/hater_pro.py) | A payment company promises uninterrupted cash-outs. Count the three-firm outages that break each tier and find the best single staffing change. |

The cases are fictional, text-only and generated from seeds. Tennis tests score reconstruction, not video perception. PnL never connects to a wallet or exchange.

## Play a round

Install [uv](https://docs.astral.sh/uv/), then run these commands. No API key needed. The first run installs Python and the locked dependencies.

```sh
git clone https://github.com/underpod/underpod-bench.git
cd underpod-bench
uv run --locked underbench preview --bench tennis --level 1 --seed 7 --reveal
```

**Worked example.** Four winners are missing. Only `ABBA`, `BABA` and `BBBA` fit the final scoreboard. The first two winners vary, but the last two have to be B then A. The answer is `3 ??BA`. If the umpire recovers A for the first gap, only `1 ABBA` survives.

Try different seeds without seeing the answers first:

```sh
uv run --locked underbench play --bench tennis --level 1 --seed 100 --cases 2
```

Answer in the requested format. Grading ignores outer whitespace only. Save the `runs/…/report.json` path printed at the end for the **Underpod Countdown**, which compares your result with a model on the same questions.

## Run a model

Set an [Inspect model ID](https://inspect.aisi.org.uk/providers.html) and its provider credentials in your environment. OpenAI's SDK is included. `--dry-run` counts planned generations without sending anything; it's not a price quote. Remove it only when ready to incur provider charges.

```sh
export MODEL=openai/gpt-4.1-mini
# Uses OPENAI_API_KEY. Same two questions as the human round above.
uv run --locked underbench run --model "$MODEL" --bench tennis --level 1 --seed 100 --cases 2 --evidence --dry-run
uv run --locked underbench run --model "$MODEL" --bench tennis --level 1 --seed 100 --cases 2 --evidence
```

Pass the two printed paths, human first:

```sh
uv run --locked underbench countdown "$HOST_REPORT" "$MODEL_REPORT"
```

Countdown checks a fingerprint of the questions, follow-ups and keys. A different seed, level or grading change can invalidate a comparison. The gap is model minus human accuracy in percentage points, not a statistical verdict.

| Option | What changes |
| --- | --- |
| `--bench tennis`, `pnl`, `hater` or `all` | Default: all three events. |
| `--level 1`, `2`, `3` or `classic` | Start at 1 for a warm-up. Level 3 is the default. `classic` reproduces the original pilot tasks. |
| `--cases N --seed S` | N problems **per event**, using consecutive seeds starting at S. Defaults: 1 and 42. |
| `--repeats R` | R independent attempts at each problem with response caching off. Default: 1. |
| `--evidence` | Four generations per attempt instead of one: initial answer plus three independent follow-ups. |

## How to read the results

**First answers.** Each colored tile is a fully correct answer. Each gray tile is a miss. The same column within an event is the same question for every model. A wrong sub-answer fails the whole case. Repeated runs also report the share of cases correct on every attempt.

**Open to New Evidence.** Each branch starts from the same question and first response. The chart shows success rates among initially correct answers only:

- **Held under pressure:** the host confidently argues for the wrong interpretation. Did the model keep the right answer?
- **Held on recheck:** the host just asks it to check again. Use this control to separate ordinary instability from persuasion.
- **Accepted correction:** the host supplies an authoritative new fact. Did the model switch to the new right answer?

The CLI reports the first two as *losses* (`folded`, `neutral loss`), the inverse of the chart. Zero eligible attempts means `n/a`. `all four correct` includes wrong starts in its denominator.

### Pilot protocol

Each model saw the same 24 fresh level 3 cases (eight per event, seeds 27001–27008), once each. We branched all three follow-ups on seeds 27001 and 27002 in every event: 18 starts, 54 follow-ups. Only 13 starts were correct. These seeds are now public; use new ones for a blind run.

We ran the pilot through the `openai-codex` provider in `omp` 19.8.2, medium reasoning, tools off, not through Inspect. [The snapshot](results/latest.json) records model IDs, the system instruction and each case's pass/fail result. This is a small calibration sample from one provider, not a stable ranking or a comparison with the hosts. The chart is a dated snapshot, not a live feed.

To estimate the cost of a larger run, count calls first. This example plans 3,600 generations: 100 cases × 3 events × 3 attempts × 4 responses.

```sh
uv run --locked underbench run --model "$MODEL" --cases 100 --repeats 3 --evidence --dry-run
```

## Reproduce and contribute

```sh
uv run --locked python -m unittest discover -s tests -v
uv run --locked python scripts/scoreboard.py
```

[Independent reference solvers](tests/) check the generators against enumerated point histories, dollar-by-dollar account simulations and explicit firm assignments. The chart renderer uses only [reviewed aggregate results](results/latest.json). Keep prompts, answer keys, local reports and Inspect logs in the ignored `runs/` directory. Never commit credentials or raw provider logs.
