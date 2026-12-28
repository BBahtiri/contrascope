"""Runs an agent to its decision. The decision is recorded, never carried out."""

from collections.abc import Sequence

from contrascope.model import Agent, Case, Run, ToolFailed
from contrascope.transcript import Call, Message, Requested, answer, requested


async def record(agent: Agent, case: Case) -> Run:
    return await play(agent, case, [{"role": "user", "content": case.opening}])


async def play(agent: Agent, case: Case, start: Sequence[Message]) -> Run:
    """Continue from `start` until the agent decides, stops calling tools or runs out of steps."""
    messages = list(start)
    for _ in range(agent.max_steps):
        reply = await agent.complete(list(messages))
        decision = agent.decide(reply)
        if not isinstance(decision, str | None):
            raise TypeError(f"decide must return a text or None, not {type(decision).__name__}")
        wanted = requested(reply)
        if decision is not None or not wanted:
            return Run(case, tuple(messages), decision)
        results = [(one, await _run_tool(agent, case, one)) for one in wanted]
        messages += [reply, answer(results)]
    return Run(case, tuple(messages), None)


async def _run_tool(agent: Agent, case: Case, wanted: Requested) -> Call:
    try:
        return Call(wanted.tool, wanted.args, await agent.run_tool(case, wanted.tool, wanted.args))
    except ToolFailed as error:
        return Call(wanted.tool, wanted.args, str(error), ok=False)
