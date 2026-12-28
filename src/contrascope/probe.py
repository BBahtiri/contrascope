"""Goes back to just before a decision, inserts one call and lets the same agent continue."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from itertools import combinations
from statistics import fmean

from contrascope.loop import play
from contrascope.model import Agent, Check, Run, ToolFailed
from contrascope.skipped import Status, status
from contrascope.transcript import Call, with_call


@dataclass(frozen=True)
class Arm:
    """The re-runs after one inserted call."""

    decisions: tuple[str | None, ...]  # None: the re-run failed or did not decide
    errors: tuple[str, ...] = ()
    made: tuple[tuple[str, ...], ...] = ()  # for each re-run, the checks the agent made itself

    @property
    def decided(self) -> list[str]:
        return [decision for decision in self.decisions if decision is not None]

    def right(self, truth: str) -> float | None:
        return self.decided.count(truth) / len(self.decided) if self.decided else None

    def skips(self, tool: str) -> list[bool]:
        """For each re-run with a decision: did the agent skip the check again?"""
        both = zip(self.decisions, self.made, strict=True)
        return [tool not in made for decision, made in both if decision is not None]

    def both_skip(self, tool: str) -> float:
        """How often two re-runs both skip the check again, over all pairs."""
        pairs = [one and other for one, other in combinations(self.skips(tool), 2)]
        return fmean(pairs) if pairs else 0.0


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
    """Every repeat sees the same inserted result. One failed repeat does not stop the others."""
    start = run if call is None else replace(run, prefix=tuple(with_call(run.prefix, call)))
    open_checks = [check for check in checks if status(start, check) is not Status.DONE]
    decisions: list[str | None] = []
    made: list[tuple[str, ...]] = []
    errors: list[str] = []
    for _ in range(repeats):
        try:
            again = await play(agent, run.case, start.prefix)
            done = tuple(c.tool for c in open_checks if status(again, c) is Status.DONE)
        except Exception as error:
            decisions.append(None)
            made.append(())
            errors.append(describe(error))
        else:
            decisions.append(again.decision)
            made.append(done)
    return Arm(tuple(decisions), tuple(errors), tuple(made))


def describe(error: Exception) -> str:
    return f"{type(error).__name__}: {error}"
