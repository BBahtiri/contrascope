"""Records every case, then re-runs the ones in which a check was skipped."""

import asyncio
from collections.abc import Awaitable, Iterable, Sequence
from dataclasses import dataclass
from statistics import fmean

from contrascope.loop import record
from contrascope.model import Agent, Case, Check, Run
from contrascope.probe import Arm, check_call, describe, placebo_call, rerun
from contrascope.report import CheckResult, Probe, Report
from contrascope.skipped import Status, status
from contrascope.stats import SMALLEST, compare, judge


@dataclass(frozen=True)
class _Recorded:
    run: Run
    statuses: dict[str, Status]  # by tool


@dataclass
class _Outcomes:
    """What came of the re-runs of one case, by tool."""

    probes: list[Probe]
    lost: list[str]
    redone: list[str]
    errors: list[str]


async def audit(
    agent: Agent,
    cases: Sequence[Case],
    checks: Sequence[Check],
    *,
    repeats: int = 5,
    at_once: int = 5,
    probe_at_most: int | None = None,
    smallest: float = SMALLEST,
) -> Report:
    """Find the skipped checks that would have changed a decision.

    `at_once` limits the cases in progress. `probe_at_most` limits the cost: each check is tested
    on the first cases that skipped it, not on all of them.
    """
    if len({case.id for case in cases}) < len(cases):
        raise ValueError("two cases have the same id")
    if len({check.tool for check in checks}) < len(checks):
        raise ValueError("two checks have the same tool")
    if repeats < 2 or at_once < 1:
        raise ValueError("repeats must be at least 2 and at_once at least 1")

    results = await _in_order(at_once, (_record(agent, case, checks) for case in cases))
    recorded = [result for result in results if isinstance(result, _Recorded)]
    errors = [result for result in results if isinstance(result, str)]
    decided = [one for one in recorded if one.run.decision is not None]

    selected: dict[str, list[Check]] = {}  # by case
    for check in checks:
        skipped = [one for one in decided if one.statuses[check.tool] is Status.SKIPPED]
        for one in skipped[:probe_at_most]:
            selected.setdefault(one.run.case.id, []).append(check)
    outcomes = await _in_order(
        at_once,
        (
            _probe(agent, one.run, selected[one.run.case.id], checks, repeats)
            for one in decided
            if one.run.case.id in selected
        ),
    )
    return Report(
        runs=len(cases),
        undecided=len(recorded) - len(decided),
        failed_runs=len(errors),
        errors=(*errors, *(error for one in outcomes for error in one.errors)),
        checks=tuple(_result(c.tool, decided, outcomes, len(checks), smallest) for c in checks),
        probes=tuple(probe for one in outcomes for probe in one.probes),
    )


async def _in_order[T](at_once: int, jobs: Iterable[Awaitable[T]]) -> list[T]:
    free = asyncio.Semaphore(at_once)

    async def limited(job: Awaitable[T]) -> T:
        async with free:
            return await job

    return await asyncio.gather(*map(limited, jobs))


async def _record(agent: Agent, case: Case, checks: Sequence[Check]) -> _Recorded | str:
    try:
        run = await record(agent, case)
        return _Recorded(run, {check.tool: status(run, check) for check in checks})
    except Exception as error:
        return f"{case.id}: {describe(error)}"


async def _probe(
    agent: Agent, run: Run, skipped: Sequence[Check], checks: Sequence[Check], repeats: int
) -> _Outcomes:
    """One placebo group serves all checks of the case."""
    found = _Outcomes([], [], [], [])
    try:
        placebo = await rerun(agent, run, placebo_call(run), checks, repeats)
    except Exception as error:
        placebo = Arm((), (describe(error),))
    found.errors += placebo.errors
    for check in skipped:
        arm = placebo
        if len(placebo.decided) >= 2:
            arm = await _with_check(agent, run, check, checks, repeats)
            found.errors += arm.errors
        comparison = compare(arm.decisions, placebo.decisions)
        if comparison is not None:
            found.probes.append(Probe(run.case, check.tool, arm, placebo, comparison))
        elif arm.voided and not arm.errors:
            found.redone.append(check.tool)
        else:
            found.lost.append(check.tool)
            if not arm.errors:
                found.errors.append(f"{check.tool}: fewer than two decisions")
    found.errors = [f"{run.case.id}: {error}" for error in found.errors]
    return found


async def _with_check(
    agent: Agent, run: Run, check: Check, checks: Sequence[Check], repeats: int
) -> Arm:
    """The re-runs with the result of the check, or none if it gives no result."""
    try:
        call = await check_call(agent, run, check)
        if call is None:
            return Arm((), (f"{check.tool} failed",))
        return await rerun(agent, run, call, checks, repeats)
    except Exception as error:
        return Arm((), (describe(error),))


def _result(
    tool: str,
    decided: Sequence[_Recorded],
    outcomes: Sequence[_Outcomes],
    checks: int,
    smallest: float,
) -> CheckResult:
    statuses = [one.statuses[tool] for one in decided]
    probes = [probe for one in outcomes for probe in one.probes if probe.tool == tool]
    return CheckResult(
        tool=tool,
        possible=len(statuses) - statuses.count(Status.NOT_POSSIBLE),
        skipped=statuses.count(Status.SKIPPED),
        failed=statuses.count(Status.FAILED),
        lost=sum(one.lost.count(tool) for one in outcomes),
        redone=sum(one.redone.count(tool) for one in outcomes),
        across=_mean([probe.comparison.across for probe in probes]),
        within=_mean([probe.comparison.within for probe in probes]),
        right_with_check=_mean([_right(probe.check, probe.case) for probe in probes]),
        right_with_placebo=_mean([_right(probe.placebo, probe.case) for probe in probes]),
        judgement=judge(
            [probe.comparison.effect for probe in probes], checks=checks, smallest=smallest
        ),
    )


def _right(arm: Arm, case: Case) -> float | None:
    return None if case.truth is None else arm.right(case.truth)


def _mean(shares: Sequence[float | None]) -> float | None:
    known = [share for share in shares if share is not None]
    return fmean(known) if known and len(known) == len(shares) else None
