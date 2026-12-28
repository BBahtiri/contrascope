"""What an audit found, as a table and as JSON."""

import json
from collections.abc import Sequence
from dataclasses import dataclass, fields, is_dataclass
from statistics import fmean
from typing import Any

from contrascope.model import Case
from contrascope.probe import Arm
from contrascope.stats import SMALLEST, Comparison, Judgement, judge

HEADER = (
    "| Check | Skipped | Tested | Check and placebo differ | Same kind differs | Effect | Result |"
)


@dataclass(frozen=True)
class Probe:
    """One case, re-run with a skipped check and with the placebo."""

    case: Case
    tool: str
    check: Arm
    placebo: Arm
    comparison: Comparison


@dataclass(frozen=True)
class CheckResult:
    tool: str
    possible: int  # runs with a decision in which the check was possible
    skipped: int
    failed: int  # tried, but never with a result
    lost: int  # skipped, but the check or the re-runs failed
    redone: int  # skipped, but the agent kept making a check itself when it ran again
    across: float | None  # mean over the tested cases, like within
    within: float | None
    right_with_check: float | None  # None unless every tested case has a truth
    right_with_placebo: float | None
    judgement: Judgement  # judgement.cases is the number of tested cases


@dataclass(frozen=True)
class Report:
    runs: int
    undecided: int
    failed_runs: int
    errors: tuple[str, ...]
    checks: tuple[CheckResult, ...]
    probes: tuple[Probe, ...]

    def table(self) -> str:
        """Markdown. The check with the largest effect comes first."""
        ranked = sorted(self.checks, key=lambda c: c.judgement.mean or 0, reverse=True)
        notes = [note for check in ranked for note in _notes(check)]
        total = (
            f"{_count(self.runs, 'run')}, {self.undecided} without a decision, "
            f"{self.failed_runs} failed."
        )
        divider = "| --- | --- | --- | --- | --- | --- | --- |"
        return "\n".join([HEADER, divider, *map(_row, ranked), "", *notes, total])

    def to_json(self) -> str:
        """Everything except `Case.data`, which may hold private records."""
        return json.dumps(_plain(self), indent=2, ensure_ascii=False)


def check_result(
    tool: str,
    probes: Sequence[Probe],
    *,
    possible: int,
    skipped: int,
    failed: int = 0,
    lost: int = 0,
    redone: int = 0,
    checks: int = 1,
    smallest: float = SMALLEST,
) -> CheckResult:
    """The result of one check from its re-runs. `checks` is the number of checks in the audit."""
    return CheckResult(
        tool=tool,
        possible=possible,
        skipped=skipped,
        failed=failed,
        lost=lost,
        redone=redone,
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


def _row(check: CheckResult) -> str:
    found = check.judgement
    effect = "-"
    if found.mean is not None and found.low is not None and found.high is not None:
        points = _points(found.mean)
        unit = "point" if points in ("+1", "-1") else "points"
        effect = f"{points} {unit} ({_points(found.low)} to {_points(found.high)})"
    cells = [
        check.tool,
        f"{check.skipped} of {check.possible}",
        str(found.cases),
        _percent(check.across),
        _percent(check.within),
        effect,
        found.verdict.value if check.skipped else "-",
    ]
    return f"| {' | '.join(cells)} |"


def _notes(check: CheckResult) -> list[str]:
    notes = []
    if check.right_with_check is not None:
        notes.append(
            f"{check.tool}: right decisions {_percent(check.right_with_check)} with the check, "
            f"{_percent(check.right_with_placebo)} with the placebo."
        )
    if check.failed:
        notes.append(f"{check.tool}: tried and failed in {_count(check.failed, 'run')}.")
    if check.lost:
        wanted = check.judgement.cases + check.lost + check.redone
        notes.append(f"{check.tool}: {check.lost} of {wanted} comparisons were lost.")
    if check.redone:
        notes.append(
            f"{check.tool}: no comparison in {_count(check.redone, 'case')}, "
            "because the agent kept making a check itself."
        )
    return notes


def _percent(share: float | None) -> str:
    return "-" if share is None else f"{share:.0%}"


def _points(share: float) -> str:
    return f"{round(share * 100):+d}"


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"


def _plain(value: Any) -> Any:
    if is_dataclass(value):
        hidden = "data" if isinstance(value, Case) else None
        return {f.name: _plain(getattr(value, f.name)) for f in fields(value) if f.name != hidden}
    return [_plain(one) for one in value] if isinstance(value, tuple) else value
