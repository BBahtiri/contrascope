"""A small shop and a scripted agent for it. No model, no network."""

import json
from itertools import count
from typing import Any

from contrascope.model import Agent, Case, Check, ToolFailed
from contrascope.transcript import Message, made_calls, requested

_ids = count()

RETURNS = Check("returns_read", lambda run: {"order_id": run.case.id})
NOTES = Check("notes_read", lambda run: {"order_id": run.case.id})


def call(tool: str, **args: Any) -> Message:
    return {
        "role": "assistant",
        "content": [{"type": "tool_use", "id": f"t-{next(_ids)}", "name": tool, "input": args}],
    }


def case(name: str, *, hold: bool) -> Case:
    return Case(name, f"Refund for {name}?", {"hold": hold}, "ESCALATE" if hold else "APPROVE")


async def shop_tool(case: Case, tool: str, args: dict[str, Any]) -> str:
    if tool == "order_read":
        return '{"delivered": true, "hold": false}'
    if tool == "returns_read":
        return json.dumps({"return_hold": case.data["hold"]})
    if tool == "notes_read":
        return '{"notes": "prefers email"}'
    raise ToolFailed(tool)


def decide(reply: Message) -> str | None:
    return next((r.args["decision"] for r in requested(reply) if r.tool == "close_case"), None)


def shop_agent(*, skips: bool = True, run_tool=shop_tool) -> Agent:
    """Reads the order and closes. It escalates only after a returns_read that shows a hold."""

    async def complete(messages: list[Message]) -> Message:
        made = {c.tool: c for c in made_calls(messages)}
        order = messages[0]["content"].removeprefix("Refund for ").removesuffix("?")
        if "order_read" not in made:
            return call("order_read", order_id=order)
        if not skips and "returns_read" not in made:
            return call("returns_read", order_id=order)
        held = "returns_read" in made and '"return_hold": true' in made["returns_read"].result
        return call("close_case", decision="ESCALATE" if held else "APPROVE")

    return Agent(complete, run_tool, decide)
