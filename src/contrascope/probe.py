"""Goes back to just before a decision, inserts one call and lets the same agent continue."""

from collections.abc import Sequence
from dataclasses import dataclass, replace

from contrascope.loop import Avoided, play
from contrascope.model import Agent, Check, Run, ToolFailed
from contrascope.skipped import Status, covers, status
from contrascope.transcript import Call, Requested, with_call

ATTEMPTS = 5  # for each repeat, if the agent keeps making a check itself


@dataclass(frozen=True)
class Arm:
    """The re-runs after one inserted call."""

    decisions: tuple[str | None, ...]  # None: the re-run failed or did not decide
    errors: tuple[str, ...] = ()
    voided: int = 0  # re-runs that did not count, because the agent made a check itself

    @property
    def decided(self) -> list[str]:
        return [decision for decision in self.decisions if decision is not None]

    def right(self, truth: str) -> float | None:
        return self.decided.count(truth) / len(self.decided) if self.decided else None


async def check_call(agent: Agent, run: Run, check: Check) -> Call | None:
    """Make the skipped check now. None if it gives no result."""
    args = check.args(run)
    if args is None:
        return None
    try:
        return Call(check.tool, args, await agent.run_tool(run.case, check.tool, args))
    except ToolFailed:
        return None


def placebo_call(run: Run) -> Call | None:
    """The last thing the agent read. Reading it again is one more step without anything new."""
    return next((call for call in reversed(run.calls) if call.ok), None)


async def rerun(
    agent: Agent, run: Run, call: Call | None, checks: Sequence[Check], repeats: int = 5
) -> Arm:
    """Every repeat sees the same inserted result. One failed repeat does not stop the others.

    The question is what the agent decides without its skipped checks. A re-run in which it makes
    one of them itself therefore does not count and is repeated.
    """
    start = run if call is None else replace(run, prefix=tuple(with_call(run.prefix, call)))
    skipped = [
        (check.tool, args)
        for check in checks
        if status(start, check) is not Status.DONE and (args := check.args(start)) is not None
    ]

    def avoid(wanted: Requested) -> bool:
        return any(covers(wanted, tool, args) for tool, args in skipped)

    decisions: list[str | None] = []
    errors: list[str] = []
    voided = 0
    while len(decisions) < repeats and len(decisions) + voided < ATTEMPTS * repeats:
        try:
            decisions.append((await play(agent, run.case, start.prefix, avoid)).decision)
        except Avoided:
            voided += 1
        except Exception as error:
            decisions.append(None)
            errors.append(describe(error))
    return Arm(tuple(decisions), tuple(errors), voided)


def describe(error: Exception) -> str:
    return f"{type(error).__name__}: {error}"
