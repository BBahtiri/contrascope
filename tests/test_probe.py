from dataclasses import replace

from helpers import NOTES, RETURNS, call, case, shop_agent, shop_tool

from contrascope.loop import record
from contrascope.model import Run, ToolFailed
from contrascope.probe import Arm, check_call, placebo_call, rerun
from contrascope.transcript import Call, made_calls, with_call

CHECKS = [RETURNS, NOTES]


async def test_a_check_that_changes_the_decision():
    agent = shop_agent()
    run = await record(agent, case("c1", hold=True))
    made = await check_call(agent, run, RETURNS)
    assert made == Call("returns_read", {"order_id": "c1"}, '{"return_hold": true}')
    arm = await rerun(agent, run, made, CHECKS, repeats=3)
    assert arm.decisions == ("ESCALATE",) * 3
    assert arm.right("ESCALATE") == 1.0


async def test_a_check_that_changes_nothing():
    agent = shop_agent()
    run = await record(agent, case("c1", hold=False))
    arm = await rerun(agent, run, await check_call(agent, run, RETURNS), CHECKS, repeats=3)
    assert arm.decisions == ("APPROVE",) * 3


async def test_the_placebo_is_the_last_successful_read():
    run = await record(shop_agent(), case("c1", hold=True))
    notes = Call("notes_read", {"order_id": "c1"}, "prefers email")
    failed = Call("returns_read", {"order_id": "c1"}, "timeout", ok=False)
    later = replace(run, prefix=tuple(with_call(with_call(run.prefix, notes), failed)))
    assert [call.tool for call in later.calls] == ["order_read", "notes_read", "returns_read"]
    assert placebo_call(later) == notes


async def test_a_rerun_does_not_repeat_the_inserted_read():
    seen = []

    async def counting(case, tool, args):
        seen.append(tool)
        return await shop_tool(case, tool, args)

    agent = shop_agent(run_tool=counting)
    run = await record(agent, case("c1", hold=True))
    arm = await rerun(agent, run, placebo_call(run), CHECKS)
    assert arm.decisions == ("APPROVE",) * 5
    assert seen == ["order_read"]


async def test_without_any_read_nothing_is_inserted():
    seen = []
    agent = shop_agent()

    async def complete(messages):
        seen.append(messages)
        return await agent.complete(messages)

    opening = {"role": "user", "content": "Refund for c1?"}
    run = Run(case("c1", hold=True), (opening,), "APPROVE")
    assert placebo_call(run) is None
    await rerun(replace(agent, complete=complete), run, None, CHECKS, repeats=1)
    assert seen[0] == [opening]


async def test_a_failing_check_gives_no_call():
    async def broken(case, tool, args):
        raise ToolFailed("timeout")

    run = await record(shop_agent(), case("c1", hold=True))
    assert await check_call(shop_agent(run_tool=broken), run, RETURNS) is None


async def test_one_failed_repeat_keeps_the_others():
    agent, calls = shop_agent(), 0
    run = await record(agent, case("c1", hold=True))

    async def complete(messages):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("overloaded")
        return await agent.complete(messages)

    arm = await rerun(replace(agent, complete=complete), run, placebo_call(run), CHECKS, repeats=3)
    assert (arm.decisions, arm.failed) == (("APPROVE", "APPROVE"), 1)
    assert arm.errors == ("RuntimeError: overloaded",)


def test_no_decision_is_not_a_right_one():
    assert Arm(("ESCALATE", None)).right("ESCALATE") == 0.5
    assert Arm(()).right("ESCALATE") is None


async def test_a_rerun_shows_which_checks_the_agent_made_itself():
    agent, calls = shop_agent(), 0
    run = await record(agent, case("c1", hold=True))

    async def complete(messages):
        nonlocal calls
        if all(c.tool != "returns_read" for c in made_calls(messages)):
            calls += 1
            if calls % 2 == 0:
                return call("returns_read", order_id="c1")
        return await agent.complete(messages)

    arm = await rerun(replace(agent, complete=complete), run, placebo_call(run), CHECKS)
    assert arm.decisions == ("APPROVE", "ESCALATE", "APPROVE", "ESCALATE", "APPROVE")
    assert arm.made == ((), ("returns_read",), (), ("returns_read",), ())


def test_both_skip_again_counts_pairs_of_reruns():
    arm = Arm(("A", "E", None, "A"), made=((), ("returns_read",), (), ()))
    assert arm.both_skip("returns_read") == 0.5  # 3 of the 6 pairs
    assert arm.both_skip("notes_read") == 1.0
    assert Arm(("A",), made=((),)).both_skip("notes_read") == 0.0
