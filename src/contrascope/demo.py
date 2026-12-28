"""`contrascope demo`: a scripted agent that approves refunds without reading the return."""

import asyncio
import json
from itertools import count
from typing import Any

from contrascope.audit import audit
from contrascope.model import Agent, Case, Check, Run, ToolFailed
from contrascope.probe import Arm
from contrascope.report import Report
from contrascope.transcript import Message, made_calls, requested

CASES = 60
_ids = count()


def play_demo() -> None:
    report = asyncio.run(audit(_agent(), [_case(n) for n in range(1, CASES + 1)], _checks()))
    print(
        f"An agent decided {CASES} refund cases. Two checks were possible, and it made neither.\n"
    )
    print(_story(report))
    print(f"\nAll {CASES} cases, with a placebo that repeats the last thing the agent read:\n")
    print(report.table())
    print("\nA script plays the agent here. The audit is real.")


def _story(report: Report) -> str:
    """One case in four steps. Every number comes from the report."""
    probe = next(p for p in report.probes if p.tool == "returns_read" and p.case.data["hold"])
    order, amount = probe.case.id, probe.case.data["amount"]
    return "\n".join(
        [
            f"1. Order {order}: the customer wants ${amount} back. The agent reads the order, "
            "sees no hold and approves.",
            "2. The return does have a hold, but the agent never read it.",
            "3. ContraScope goes back to just before the decision and shows the agent the return:\n"
            f"   -> it escalates in {_times(probe.check, 'ESCALATE')}",
            "4. The placebo shows it the order again, which is nothing new:\n"
            f"   -> it approves in {_times(probe.placebo, 'APPROVE')}",
        ]
    )


def _times(arm: Arm, decision: str) -> str:
    return f"{arm.decisions.count(decision)} of {len(arm.decisions)} re-runs"


def _case(number: int) -> Case:
    amount, hold = 10 * (1 + number % 7), number % 2 == 0
    opening = f"Order {number}: the customer wants ${amount} back."
    data = {"amount": amount, "hold": hold}
    return Case(str(number), opening, data, "ESCALATE" if hold else "APPROVE")


def _checks() -> list[Check]:
    def this_order(run: Run) -> dict[str, Any]:
        return {"order_id": run.case.id}

    return [Check("returns_read", this_order), Check("notes_read", this_order)]


def _agent() -> Agent:
    async def complete(messages: list[Message]) -> Message:
        """In place of a model: read the order, then escalate if any result shows a hold."""
        made = made_calls(messages)
        order = messages[0]["content"].removeprefix("Order ").partition(":")[0]
        if not made:
            return _call("order_read", order_id=order)
        held = any('hold": true' in call.result for call in made)
        return _call("close_case", decision="ESCALATE" if held else "APPROVE")

    async def run_tool(case: Case, tool: str, args: dict[str, Any]) -> str:
        records = {
            "order_read": {"amount": case.data["amount"], "hold": False},
            "returns_read": {"return_hold": case.data["hold"]},
            "notes_read": {"notes": "prefers email"},
        }
        if tool not in records:
            raise ToolFailed(f"there is no tool {tool}")
        return json.dumps(records[tool])

    def decide(reply: Message) -> str | None:
        closed = (one for one in requested(reply) if one.tool == "close_case")
        return next((one.args["decision"] for one in closed), None)

    return Agent(complete, run_tool, decide)


def _call(tool: str, **args: Any) -> Message:
    use = {"type": "tool_use", "id": f"demo_{next(_ids)}", "name": tool, "input": args}
    return {"role": "assistant", "content": [use]}
