from dataclasses import replace

import pytest

from bench.gate import Answer, gate, pool
from contrascope.model import Case
from contrascope.probe import Arm
from contrascope.report import CheckResult, Probe, Report, check_result
from contrascope.stats import compare

EVERY = ("E",) * 5
NONE = ("A",) * 5


def probes(tool: str, changed: int, same: int) -> list[Probe]:
    found = []
    placebo = Arm(NONE, made=((),) * 5)
    for n in range(changed + same):
        decisions = EVERY if n < changed else NONE
        case = Case(f"{tool}-{n}", "", {})
        found.append(Probe(case, tool, Arm(decisions), placebo, compare(decisions, NONE)))
    return found


def result(tool: str, found: list[Probe], *, skipped: int, lost: int = 0) -> CheckResult:
    return check_result(tool, found, possible=80, skipped=skipped, lost=lost)


def report(useful=(60, 0), useless=(0, 60), *, skipped=60, lost=0, **counts) -> Report:
    good, bad = probes("useful", *useful), probes("useless", *useless)
    checks = (
        result("useful", good, skipped=skipped, lost=lost),
        result("useless", bad, skipped=60),
    )
    empty = Report(80, 0, 0, 100, 0, 0, (), checks, (*good, *bad))
    return replace(empty, **counts)


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        (report(), Answer.GO),
        (report(skipped=9), Answer.RARE),  # 11% of the runs
        (report(useful=(0, 60)), Answer.NO_MATTER),
        (report(useless=(60, 0)), Answer.METHOD),
        (report(useful=(10, 0)), Answer.UNCLEAR),
        (report(failed_runs=5), Answer.INCOMPLETE),  # 6% of the runs
        (report(failed_reruns=6), Answer.INCOMPLETE),  # 6% of the re-runs
        (report(lost=4), Answer.INCOMPLETE),  # 6% of the comparisons
        (report(undecided=9), Answer.UNDECIDED),  # 11% of the runs
        (report(undecided_reruns=11), Answer.UNDECIDED),  # 11% of the re-runs
    ],
)
def test_the_answer(given, expected):
    assert gate(pool([given], {"useful"}, {"useless"})) is expected


def test_reports_are_added_up():
    pooled = pool([report(), report(useful=(0, 60), failed_reruns=2)], {"useful"}, {"useless"})
    useful, useless = pooled.checks
    assert (pooled.runs, useful.possible, useful.skipped) == (160, 160, 120)
    assert useful.judgement.cases == useless.judgement.cases == 120
    assert useful.across == 0.5
    assert (pooled.reruns, pooled.failed_reruns) == (200, 2)
    assert [check.tool for check in pooled.checks] == ["useful check", "useless check"]
