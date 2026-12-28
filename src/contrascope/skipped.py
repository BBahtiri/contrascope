"""Was a check done, tried without a result, skipped, or not possible?"""

from enum import StrEnum

from contrascope.model import Check, Run


class Status(StrEnum):
    DONE = "done"
    FAILED = "failed"
    SKIPPED = "skipped"
    NOT_POSSIBLE = "not possible"


def status(run: Run, check: Check) -> Status:
    """A call counts as the check if it has all the check's arguments. It may have more."""
    args = check.args(run)
    if args is None:
        return Status.NOT_POSSIBLE
    tries = [c for c in run.calls if c.tool == check.tool and args.items() <= c.args.items()]
    if not tries:
        return Status.SKIPPED
    return Status.DONE if any(c.ok for c in tries) else Status.FAILED
