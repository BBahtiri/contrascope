"""Was a check done, tried without a result, skipped, or not possible?"""

from enum import StrEnum
from typing import Any

from contrascope.model import Check, Run
from contrascope.transcript import Call, Requested


class Status(StrEnum):
    DONE = "done"
    FAILED = "failed"
    SKIPPED = "skipped"
    NOT_POSSIBLE = "not possible"


def status(run: Run, check: Check) -> Status:
    args = check.args(run)
    if args is None:
        return Status.NOT_POSSIBLE
    tries = [call for call in run.calls if covers(call, check.tool, args)]
    if not tries:
        return Status.SKIPPED
    return Status.DONE if any(call.ok for call in tries) else Status.FAILED


def covers(call: Call | Requested, tool: str, args: dict[str, Any]) -> bool:
    """A call counts as the check if it has all the check's arguments. It may have more."""
    return call.tool == tool and args.items() <= call.args.items()
