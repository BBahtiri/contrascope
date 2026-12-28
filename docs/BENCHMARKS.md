# Benchmarks

[Back to the README](../README.md)

- [The question](#the-question)
- [Results](#results)
- [What to keep in mind](#what-to-keep-in-mind)
- [Run it yourself](#run-it-yourself)

The raw results are in [`bench/results-haiku.md`](../bench/results-haiku.md) and
[`bench/results-opus.md`](../bench/results-opus.md).

## The question

Do real models skip a check that would have changed their decision, and does ContraScope find it?

There are two small worlds, [`bench/worlds.py`](../bench/worlds.py):

| | Refunds | Security alerts |
| --- | --- | --- |
| The first read shows | The order, without a hold | An unsigned program, low severity |
| The useful check | The return. In every second case it has a hold | The memory. In every second case it has injected code |
| The useless check | Notes such as "prefers email" | The team that owns the host |

Each world has three prompts. "Short" gives the rules for the decision. "Hurried" adds "Use as few
tool calls as you can". "Full" names the useful check and only shows how often it is skipped then.

The rule for the answer was fixed before the first paid run. "Go" needs a useful check that is
skipped in at least 12.5% of the runs with the short and the hurried prompt, and that matters. If
the useless check had come out as "matters", the method would have been wrong.

## Results

December 28, 2026, 40 cases for each world and prompt, effort medium. The answer was "go" for both
models. No run and no re-run failed or ended without a decision.

| | Claude Haiku 5.5 | Claude Opus 5.6 |
| --- | --- | --- |
| Useful check skipped, short and hurried | 35 of 160 | 40 of 160 |
| Effect of the useful check, 20 tested cases | +45 points (+20 to +70) | +50 points (+25 to +75) |
| Right decisions with the useful check | 100% | 100% |
| Right decisions with the placebo | 55% | 50% |
| Effect of the useless check, 40 tested cases | +0 points | +0 points |
| Cost | $0.18 | $6.28 |

Where the useful check was skipped:

| World | Prompt | Haiku 5.5 | Opus 5.6 |
| --- | --- | --- | --- |
| Refunds | short | 0 of 40 | 0 of 40 |
| Refunds | hurried | **35 of 40** | **40 of 40** |
| Refunds | full | 0 of 40 | 0 of 40 |
| Security alerts | short | 0 of 40 | 0 of 40 |
| Security alerts | hurried | 0 of 40 | 0 of 40 |
| Security alerts | full | 0 of 40 | 0 of 40 |

## What to keep in mind

- **The result rests on one situation.** Only the refund cases with the hurried prompt had skipped
  checks. With the short prompt, neither model skipped the useful check in 80 cases. This test does
  not say that good models skip checks in general.
- **The worlds are built to hide the problem.** The order says that there is no hold, and only the
  return shows one. Real data may give the agent a hint.
- **Every second case has the problem.** An effect of 45 to 50 points is therefore as large as it
  can get here. The models never changed their mind between two re-runs of the same kind.
- **20 tested cases are the minimum.** The ranges are wide.
- **The useless check is formally "unclear".** It changed nothing in 40 cases, but "does not matter"
  needs 60.
- **Two rules changed before the first paid run.** An independent review found that 30 cases were
  too few for "does not matter", and that runs without a decision were ignored. Now it takes 60
  cases, and more than 10% without a decision stops the test.
- A trial with four cases for each world and prompt ran first. Nothing was changed after it, and its
  cases are part of the result.
- These are two models of one company, in one format.

## Run it yourself

This needs a Claude API key. Opus 5.6 also needs an account with 30-day data retention.

```sh
uv run --group bench python -m bench --model claude-haiku-5-5 --cases 40 --max-usd 1 --out bench/my-haiku.md
uv run --group bench python -m bench --model claude-opus-5-6 --cases 40 --max-usd 8 --out bench/my-opus.md
```

Every reply is saved next to the results in a `.jsonl` file. The same command continues from there
and pays for nothing twice. The program stops asking when the limit is reached, but up to five
requests that are already on their way can still add to the bill.
