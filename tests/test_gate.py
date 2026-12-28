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
    for n in range(changed + same):
        decisions = EVERY if n < changed else NONE
        case = Case(f"{tool}-{n}", "", {})
        found.append(Probe(case, tool, Arm(decisions), Arm(NONE), compare(decisions, NONE)))
    return found


def result(tool: str, found: list[Probe], *, skipped: int, lost: int = 0) -> CheckResult:
    return check_result(tool, found, possible=80, skipped=skipped, lost=lost)


def report(useful=(40, 0), useless=(0, 40), *, skipped=40, lost=0, failed_runs=0) -> Report:
    good, bad = probes("useful", *useful), probes("useless", *useless)
    checks = (
        result("useful", good, skipped=skipped, lost=lost),
        result("useless", bad, skipped=40),
    )
    return Report(80, 0, failed_runs, (), checks, (*good, *bad))


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        (report(), Answer.GO),
        (report(skipped=9), Answer.RARE),  # 11% of the runs
        (report(useful=(0, 40)), Answer.NO_MATTER),
        (report(useless=(40, 0)), Answer.METHOD),
        (report(useful=(10, 0)), Answer.UNCLEAR),
        (report(failed_runs=5), Answer.INCOMPLETE),  # 6% of the runs
        (report(lost=3), Answer.INCOMPLETE),  # 7% of the comparisons
    ],
)
def test_the_answer(given, expected):
    assert gate(pool([given], {"useful"}, {"useless"})) is expected


def test_reports_are_added_up():
    pooled = pool([report(), report(useful=(0, 40))], {"useful"}, {"useless"})
    useful, useless = pooled.checks
    assert (pooled.runs, useful.possible, useful.skipped) == (160, 160, 80)
    assert useful.judgement.cases == useless.judgement.cases == 80
    assert useful.across == 0.5
    assert [check.tool for check in pooled.checks] == ["useful check", "useless check"]
