# How it works in detail

[Back to the README](../README.md)

- [What you give it](#what-you-give-it)
- [What counts as skipped](#what-counts-as-skipped)
- [The re-runs](#the-re-runs)
- [The effect](#the-effect)
- [When the agent makes the check itself](#when-the-agent-makes-the-check-itself)
- [When something fails](#when-something-fails)
- [The report](#the-report)

## What you give it

`audit(agent, cases, checks)` is a coroutine and returns a `Report`.

| Part | What it holds |
| --- | --- |
| `Agent` | `complete(messages)`, your model call. `run_tool(case, tool, args)`, your tools. `decide(reply)`, the decision in a reply as one of a few fixed words, or `None`. `max_steps`, 12 by default |
| `Case` | `id`, `opening` (the first user message), `data` for your tools and, if you know it, `truth`, the right decision |
| `Check` | `tool`, and `args(run)`, the arguments that you would expect in this run, or `None` if the check was not possible |

`run_tool` raises `ToolFailed` if a tool gave no result. The agent sees the text and can go on.

These settings are optional:

| Setting | Default | Meaning |
| --- | --- | --- |
| `repeats` | 5 | Re-runs with the check, and as many with the placebo |
| `at_once` | 5 | Cases in progress at the same time |
| `probe_at_most` | no limit | Tested cases for each check |
| `smallest` | 0.05 | The smallest effect that counts |

## What counts as skipped

ContraScope compares the calls that the agent made before its decision with `args(run)`:

- **Done:** the same tool with these arguments gave a result. More arguments than these are fine.
- **Failed:** the agent tried, but never got a result. This is not the agent's fault, so it is
  counted separately and not as skipped.
- **Skipped:** the check was possible, and there is no such call. A call for another customer's
  order does not help. If the agent did call this tool with other arguments, the report says so.
  Then see whether `args` only writes the same thing differently, such as `#17` for `17`.
- **Not possible:** `args` returned `None`. An agent that never learned the name of the host could
  not have scanned it.

## The re-runs

ContraScope goes back to the conversation just before the reply that holds the decision, and adds
one tool call as if the agent had made it.

- **With the check:** it calls your tool now and adds the real result.
- **With the placebo:** it adds the last successful read again. The agent gets one more step but
  nothing new. Without this, a change that comes only from "looking again" would count as an effect.
  An agent that read nothing before it decided continues without an extra step.

Then the same agent continues, five times each. It may make more calls. All checks of one case share
the placebo re-runs.

## The effect

For each case, ContraScope compares pairs of decisions:

- **Across:** how often a re-run with the check and one with the placebo end differently.
- **Within:** how often two re-runs of the same kind end differently.

The effect is across minus within. If a check does nothing, the two are equal on average, also for
an agent that is undecided. For a yes-or-no decision, the effect is the square of the shift: a check
that moves the share of "yes" from 50% to 80% has an effect of 9 points, one that always turns the
decision has 100. So the limit of 5 points is a check that turns every twentieth decision around, or
one that moves every decision by about 22 points. A smaller shift can get "does not matter".

Two decisions are the same only if `decide` returns the same text. If it returns free text, almost
every pair differs and no effect can be seen. The report says so, and the result is then never "does
not matter".

A check changes what the agent does next, not only what it knows. If the agent makes two checks
together, giving it one may keep it from making the other. Then even a useless check can change
decisions, and "matters" is still true for this agent.

The range comes from drawing the cases again at random, 10,000 times. With more checks the range
gets wider, so that a long list of checks does not produce lucky hits.

The decision of the first run is not compared. It is a single draw. For an agent that is undecided,
even a perfect check would seem to do nothing.

## When the agent makes the check itself

An agent that skipped a check once may make it in a re-run. Then both groups know the same, and the
check looks less useful than it is. So the effect that you see is a lower limit. The report says how
often this happened.

ContraScope also counts in how many pairs of placebo re-runs both skip the check again. The other
pairs could hide an effect of any size, and that gives an upper limit:

- "Matters" uses the lower limit. If that is above zero, the real effect is too.
- "Does not matter" uses the upper limit. An agent that often makes the check itself can therefore
  get "unclear" even with many cases.

## When something fails

- An error in one re-run does not stop the others. The re-run is counted as failed and left out.
- A re-run that stops without a decision is not left out. A check that makes the agent stop has
  changed something, so "no decision" counts as an outcome of its own.
- A comparison needs a result of the check, two re-runs with the check and two decisions with the
  placebo. Without them it is lost, and the report says how many were.
- A first run without a decision is left out of the percentages and counted.
- An error in `args`, in your tools or in the model call never stops the audit. The first three
  kinds are shown under the table, and all of them are in `report.errors`.

Look at the counts under the table first. If many runs failed or ended without a decision, the rest
means little.

## The report

- `report.table()` is Markdown, with the largest effect first.
- `report.to_json()` holds every decision of every re-run. It leaves out `Case.data`, which may be
  private, but it includes `opening` and the texts of the errors.
- `report.checks` holds the same numbers as the table. `check.judgement.verdict` is `"matters"`,
  `"does not matter"` or `"unclear"`.
