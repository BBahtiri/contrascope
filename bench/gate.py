"""The rule that decides whether ContraScope is worth building. Fixed before the first run."""

from collections.abc import Sequence, Set
from enum import StrEnum

from contrascope.report import CheckResult, Report, check_result
from contrascope.stats import Verdict

MOST_FAILURES = 0.05
LEAST_SKIPPED = 0.125


class Answer(StrEnum):
    GO = "go"
    RARE = "stop: the check is rarely skipped"
    NO_MATTER = "stop: the skipped check does not matter"
    METHOD = "fix the method: the useless check matters"
    INCOMPLETE = "incomplete: too many failures, start the command again"
    UNCLEAR = "unclear: double the cases once"


def pool(reports: Sequence[Report], useful: Set[str], useless: Set[str]) -> Report:
    """One report with two rows, as if both worlds and prompts were one audit."""

    def row(name: str, tools: Set[str]) -> CheckResult:
        parts = [check for report in reports for check in report.checks if check.tool in tools]
        return check_result(
            name,
            [probe for report in reports for probe in report.probes if probe.tool in tools],
            possible=sum(part.possible for part in parts),
            skipped=sum(part.skipped for part in parts),
            failed=sum(part.failed for part in parts),
            lost=sum(part.lost for part in parts),
            redone=sum(part.redone for part in parts),
            checks=2,
        )

    return Report(
        runs=sum(report.runs for report in reports),
        undecided=sum(report.undecided for report in reports),
        failed_runs=sum(report.failed_runs for report in reports),
        errors=tuple(error for report in reports for error in report.errors),
        checks=(row("useful check", useful), row("useless check", useless)),
        probes=tuple(probe for report in reports for probe in report.probes),
    )


def gate(pooled: Report) -> Answer:
    useful, useless = pooled.checks
    if pooled.failed_runs > MOST_FAILURES * pooled.runs or _losses(useful) or _losses(useless):
        return Answer.INCOMPLETE
    if useless.judgement.verdict is Verdict.MATTERS:
        return Answer.METHOD
    if useful.skipped < LEAST_SKIPPED * useful.possible:
        return Answer.RARE
    return {
        Verdict.MATTERS: Answer.GO,
        Verdict.DOES_NOT_MATTER: Answer.NO_MATTER,
        Verdict.UNCLEAR: Answer.UNCLEAR,
    }[useful.judgement.verdict]


def _losses(check: CheckResult) -> bool:
    return check.lost > MOST_FAILURES * (check.judgement.cases + check.lost)
