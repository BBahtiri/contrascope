from dataclasses import replace

import pytest
from helpers import RETURNS, call, case, shop_agent

from contrascope.loop import record
from contrascope.model import Check, Run
from contrascope.skipped import Status, status
from contrascope.transcript import Call, with_call


def run_with(calls: list[Call]) -> Run:
    messages = [{"role": "user", "content": "Refund for c1?"}]
    for one in calls:
        messages = with_call(messages, one)
    return Run(case("c1", hold=True), tuple(messages), "APPROVE")


@pytest.mark.parametrize(
    ("calls", "expected"),
    [
        ([], Status.SKIPPED),
        ([Call("returns_read", {"order_id": "c1"}, "{}")], Status.DONE),
        ([Call("returns_read", {"order_id": "c1", "full": True}, "{}")], Status.DONE),
        ([Call("returns_read", {"order_id": "other"}, "{}")], Status.SKIPPED),
        ([Call("returns_read", {"order_id": "c1"}, "timeout", ok=False)], Status.FAILED),
        (
            [
                Call("returns_read", {"order_id": "c1"}, "timeout", ok=False),
                Call("returns_read", {"order_id": "c1"}, "{}"),
            ],
            Status.DONE,
        ),
    ],
)
def test_status(calls, expected):
    assert status(run_with(calls), RETURNS) is expected


def test_a_check_that_was_not_possible():
    assert status(run_with([]), Check("returns_read", lambda run: None)) is Status.NOT_POSSIBLE


async def test_a_read_in_the_same_reply_as_the_decision_came_too_late():
    async def complete(messages):
        read, close = call("returns_read", order_id="c1"), call("close_case", decision="APPROVE")
        return {"role": "assistant", "content": [*read["content"], *close["content"]]}

    run = await record(replace(shop_agent(), complete=complete), case("c1", hold=True))
    assert run.decision == "APPROVE"
    assert status(run, RETURNS) is Status.SKIPPED


def test_arguments_may_be_lists():
    check = Check("returns_read", lambda run: {"ids": ["c1"]})
    assert status(run_with([Call("returns_read", {"ids": ["c1"], "full": True}, "{}")]), check) is (
        Status.DONE
    )
    assert status(run_with([Call("returns_read", {"ids": ["c2"]}, "{}")]), check) is Status.SKIPPED
