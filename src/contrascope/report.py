"""What an audit found, as a table and as JSON."""

import json
from collections.abc import Sequence
from dataclasses import dataclass, fields, is_dataclass, replace
from statistics import fmean
from typing import Any

from contrascope.model import Case
from contrascope.probe import Arm
from contrascope.stats import MOST_VARIED, SMALLEST, Comparison, Judgement, Verdict, judge

HEADER = (
    "| Check | Skipped | Tested | Check and placebo differ | Same kind differs | Effect | Result |"
)

SHOWN_ERRORS = 3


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
    other_args: int  # skipped, but the agent made the same call with other arguments
    failed: int  # tried, but never with a result
    lost: int  # skipped, but the check or the re-runs failed
    skipped_again: float | None  # share of the re-runs with the placebo that skip it again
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
    reruns: int
    undecided_reruns: int
    failed_reruns: int
    errors: tuple[str, ...]
    checks: tuple[CheckResult, ...]
    probes: tuple[Probe, ...]

    def table(self) -> str:
        """Markdown. The check with the largest effect comes first."""
        ranked = sorted(self.checks, key=lambda c: c.judgement.mean or 0, reverse=True)
        notes = [note for check in ranked for note in _notes(check)]
        totals = [
            _total("run", self.runs, self.undecided, self.failed_runs),
            _total("re-run", self.reruns, self.undecided_reruns, self.failed_reruns),
        ]
        divider = "| --- | --- | --- | --- | --- | --- | --- |"
        errors: dict[str, str] = {}  # the first one of each kind
        for error in self.errors:
            errors.setdefault(error.partition(": ")[2], f"- {' '.join(error.split())}")
        shown = ["", "Errors, the first of each kind:", *list(errors.values())[:SHOWN_ERRORS]]
        return "\n".join(
            [HEADER, divider, *map(_row, ranked), "", *notes, *totals, *(shown if errors else [])]
        )

    def to_json(self) -> str:
        """Everything except `Case.data`, which may hold private records."""
        return json.dumps(_plain(self), indent=2, ensure_ascii=False)


def check_result(
    tool: str,
    probes: Sequence[Probe],
    *,
    possible: int,
    skipped: int,
    other_args: int = 0,
    failed: int = 0,
    lost: int = 0,
    checks: int = 1,
    smallest: float = SMALLEST,
) -> CheckResult:
    """The result of one check from its re-runs. `checks` is the number of checks in the audit."""
    judgement = judge(
        [probe.comparison.effect for probe in probes],
        both_skip=[probe.placebo.both_skip(probe.tool) for probe in probes],
        checks=checks,
        smallest=smallest,
    )
    within = _mean([probe.comparison.within for probe in probes])
    if judgement.verdict is Verdict.DOES_NOT_MATTER and _varied(within):
        judgement = replace(judgement, verdict=Verdict.UNCLEAR)
    return CheckResult(
        tool=tool,
        possible=possible,
        skipped=skipped,
        other_args=other_args,
        failed=failed,
        lost=lost,
        skipped_again=_mean([fmean(probe.placebo.skips(probe.tool)) for probe in probes]),
        across=_mean([probe.comparison.across for probe in probes]),
        within=within,
        right_with_check=_mean([_right(probe.check, probe.case) for probe in probes]),
        right_with_placebo=_mean([_right(probe.placebo, probe.case) for probe in probes]),
        judgement=judgement,
    )


def _varied(within: float | None) -> bool:
    return within is not None and within > MOST_VARIED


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
        wanted = check.judgement.cases + check.lost
        notes.append(f"{check.tool}: {check.lost} of {wanted} comparisons were lost.")
    if check.skipped_again is not None and check.skipped_again < 1:
        notes.append(
            f"{check.tool}: the agent made this check itself in "
            f"{_percent(1 - check.skipped_again)} of the re-runs with the placebo, "
            "so its effect may be larger than shown."
        )
    if check.other_args:
        notes.append(
            f"{check.tool}: in {check.other_args} of the {_count(check.skipped, 'run')} that "
            "skipped it, the agent made this call with other arguments."
        )
    if _varied(check.within):
        notes.append(
            f"{check.tool}: the agent almost never decides the same twice. "
            "`decide` should return one of a few fixed values."
        )
    return notes


def _total(noun: str, number: int, undecided: int, failed: int) -> str:
    return f"{_count(number, noun)}, {undecided} without a decision, {failed} failed."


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
