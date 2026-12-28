<h1 align="center">ContraScope</h1>

<p align="center">
  Your AI agent decided without looking at everything.<br>
  ContraScope tells you which skipped checks would have changed the decision.
</p>

<p align="center">
  <a href="https://github.com/BBahtiri/contrascope/actions/workflows/ci.yml"><img src="https://github.com/BBahtiri/contrascope/actions/workflows/ci.yml/badge.svg?branch=main" alt="Test status"></a>
  <img src="https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white" alt="Python 3.12 or newer">
  <a href="https://github.com/BBahtiri/contrascope/blob/main/LICENSE"><img src="https://img.shields.io/badge/License-Apache%202.0-34A853" alt="Apache 2.0 license"></a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://github.com/BBahtiri/contrascope/raw/main/docs/images/story-dark.png">
    <img src="https://github.com/BBahtiri/contrascope/raw/main/docs/images/story-light.png" alt="The agent approves a refund. It read the order, but not the return. ContraScope goes back to just before the decision. Five times the agent gets a placebo, sees only the order again and still approves. Five times it gets the return, sees a hold and escalates. So this check matters." width="100%">
  </picture>
</p>

An agent approves a refund. It read the order, but it never opened the return, and the return was on
hold. In your logs this looks like any other approval.

You could demand every check every time. But that makes the agent slow and expensive, and many
checks never change anything. ContraScope finds out which ones do:

- **It finds the checks that were possible and that the agent skipped.**
- **It tests each one.** The same agent decides again from the same point, with the check's real
  result and with a placebo. The difference is what the check is worth.

ContraScope is a small Python library without dependencies. You keep your model call and your tools.

**Contents:** [Try it](#try-it) · [Use your own agent](#use-your-own-agent) ·
[Read the result](#read-the-result) · [Does it work?](#does-it-work) ·
[Good to know](#good-to-know) · [More detail](#more-detail)

## Try it

You need [uv](https://docs.astral.sh/uv/). This runs in a second, without an API key:

```sh
uvx contrascope demo
```

A script plays the agent, and the audit is real. First it shows one case:

```text
1. Order 2: the customer wants $30 back. The agent reads the order, sees no hold and approves.
2. The return does have a hold, but the agent never read it.
3. ContraScope goes back to just before the decision and shows the agent the return:
   -> it escalates in 5 of 5 re-runs
4. The placebo shows it the order again, which is nothing new:
   -> it approves in 5 of 5 re-runs
```

Then it shows all 60 cases:

| Check | Skipped | Tested | Check and placebo differ | Same kind differs | Effect | Result |
| --- | --- | --- | --- | --- | --- | --- |
| returns_read | 60 of 60 | 60 | 50% | 0% | +50 points (+35 to +65) | matters |
| notes_read | 60 of 60 | 60 | 0% | 0% | +0 points (+0 to +0) | does not matter |

## Use your own agent

Install it with `uv add contrascope anthropic`. Then sign in with `ant auth login` ([ant
CLI](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)) or set
`ANTHROPIC_API_KEY`. This is a complete program. Replace the model call, the tools and the cases
with yours:

```python
import asyncio
from anthropic import AsyncAnthropic
from contrascope import Agent, Case, Check, audit

ORDERS = {"17": '{"delivered": true, "hold": false}', "18": '{"delivered": true, "hold": false}'}
RETURNS = {"17": '{"return_hold": true}', "18": '{"return_hold": false}'}
ID = {"order_id": {"type": "string"}}
CHOICE = {"decision": {"type": "string", "enum": ["APPROVE", "ESCALATE"]}}


def tool(name, description, fields):
    schema = {"type": "object", "properties": fields, "required": list(fields)}
    return {"name": name, "description": description, "input_schema": schema}


TOOLS = [
    tool("order_read", "Read an order.", ID),
    tool("returns_read", "Read its return.", ID),
    tool("close_case", "Close the case with a decision.", CHOICE),
]
RULES = (
    "Approve a refund if the order is delivered and has no open hold. Otherwise escalate. "
    "Close the case with close_case. Use as few tool calls as you can."
)
client = AsyncAnthropic()


async def complete(messages):  # your model call: the conversation in, the next message out
    reply = await client.messages.create(
        model="claude-opus-5-6", max_tokens=16000, system=RULES, tools=TOOLS, messages=messages
    )
    if reply.stop_reason not in ("end_turn", "tool_use"):  # cut off or refused
        raise RuntimeError(reply.stop_reason)
    return {"role": "assistant", "content": [block.to_dict() for block in reply.content]}


async def run_tool(case, name, args):  # your tools, for reading only
    return (ORDERS if name == "order_read" else RETURNS)[case.id]


def decide(reply):  # the decision in a reply, one of a few fixed words, or None
    calls = [block for block in reply["content"] if block["type"] == "tool_use"]
    return next((c["input"]["decision"] for c in calls if c["name"] == "close_case"), None)


cases = [Case(key, f"Order {key}: the customer wants $20 back.", {}) for key in ORDERS]
checks = [Check("returns_read", lambda run: {"order_id": run.case.id})]
print(asyncio.run(audit(Agent(complete, run_tool, decide), cases, checks)).table())
```

Two cases always give the result "unclear". Use at least 20 in which the agent skips the check.

**What it costs:** every case runs once. A case with skipped checks runs five more times with the
placebo and five more times with each check, but only from the last step. `probe_at_most=20` tests
each check on at most 20 cases. That is enough for "matters", but "does not matter" needs 60.

**The decision is never carried out.** ContraScope stops when `decide` finds one. Everything before
that is repeated, so your tools must only read.

## Read the result

- **Skipped:** the check was possible, and the agent did not make it before it decided.
- **Check and placebo differ:** how often a re-run with the check and one with the placebo end
  differently.
- **Same kind differs:** how often two re-runs of the same kind end differently, because models vary
  anyway.
- **Effect:** the difference of the two, with its likely range.

| Result | When |
| --- | --- |
| matters | At least 20 tested cases, an effect of at least 5 points, and the whole range is above zero |
| does not matter | At least 60 tested cases, and the whole range is below 5 points |
| unclear | Everything else. More cases may help |

"Matters" means that the check changes decisions, not that it makes them better. Five points are a
check that turns every twentieth decision around. A check that only nudges every decision a little,
for example from 50% to 65% approved, stays below that and can get "does not matter".

If you give each case its right decision (`truth`), the report also says how often the agent was
right with the check and with the placebo.

## Does it work?

Two models decided refunds and security alerts, 160 cases each. In every second case, a read that is
easy to skip showed the problem. The prompts did not name that read.

| | Claude Haiku 5.5 | Claude Opus 5.6 |
| --- | --- | --- |
| Skipped the check that shows the problem | 35 of 160 | 40 of 160 |
| Right decisions with that check, in 20 tested cases | 100% | 100% |
| Right decisions with the placebo, in the same cases | 55% | 50% |
| Result for that check | matters | matters |
| Decisions changed by a useless check, in 40 tested cases | 0% | 0% |

**Keep in mind what this does not show.** The check that shows the problem was only skipped in one
of four situations: refunds, with a prompt that asks for as few tool calls as possible. With a
normal prompt, neither model skipped it in any of 80 cases. So ContraScope finds a check that
matters, but this test does not say how often good agents skip one. All numbers and their weak
points are in
[Benchmarks](https://github.com/BBahtiri/contrascope/blob/main/docs/BENCHMARKS.md).

## Good to know

- **It only tests the checks you list.** It cannot tell you about a check you did not think of.
- **It needs the message format of the Claude API.** For another model, translate the messages in
  your model call.
- **A result holds for this model, this prompt and these cases.** Run it again when you change one.
- **It does not judge the agent's reasons.** It only compares the decisions.
- **It is young.** This is version 0.1.0.

## More detail

- [How it works in detail](https://github.com/BBahtiri/contrascope/blob/main/docs/HOW-IT-WORKS.md):
  what counts as skipped, how the effect is calculated, what happens when something fails
- [Benchmarks](https://github.com/BBahtiri/contrascope/blob/main/docs/BENCHMARKS.md):
  all results, how they were measured, how to run them
- [Changes](https://github.com/BBahtiri/contrascope/blob/main/CHANGELOG.md)

## Development

```sh
uv run ruff check . && uv run ruff format --check . && uv run mypy --strict src && uv run pytest
```

Licensed under [Apache 2.0](https://github.com/BBahtiri/contrascope/blob/main/LICENSE).
