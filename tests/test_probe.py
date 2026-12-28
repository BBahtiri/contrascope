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
    failed = Call("notes_read", {"order_id": "c1"}, "timeout", ok=False)
    later = replace(run, prefix=tuple(with_call(run.prefix, failed)))
    assert placebo_call(later) == run.calls[0]
    assert run.calls[0].tool == "order_read"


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
    assert arm.decisions == ("APPROVE", None, "APPROVE")
    assert arm.errors == ("RuntimeError: overloaded",)


def test_right_leaves_out_the_undecided():
    assert Arm(("ESCALATE", None, "APPROVE")).right("ESCALATE") == 0.5
    assert Arm((None,)).right("ESCALATE") is None


def checks_itself_every(n: int):
    """Closes the case, but every n-th reply without a returns_read asks for one instead."""
    agent, calls = shop_agent(), 0

    async def complete(messages):
        nonlocal calls
        if all(c.tool != "returns_read" for c in made_calls(messages)):
            calls += 1
            if calls % n == 0:
                return call("returns_read", order_id="c1")
        return await agent.complete(messages)

    return replace(agent, complete=complete)


async def test_a_rerun_that_makes_a_check_itself_is_repeated():
    run = await record(shop_agent(), case("c1", hold=True))
    arm = await rerun(checks_itself_every(2), run, placebo_call(run), CHECKS)
    assert arm.decisions == ("APPROVE",) * 5
    assert arm.voided == 4


async def test_an_agent_that_always_checks_is_given_up():
    run = await record(shop_agent(), case("c1", hold=True))
    arm = await rerun(checks_itself_every(1), run, placebo_call(run), CHECKS)
    assert arm.decisions == ()
    assert arm.voided == 25


async def test_repeating_the_inserted_check_is_fine():
    agent, asked = shop_agent(), False
    run = await record(agent, case("c1", hold=True))

    async def complete(messages):
        nonlocal asked
        if not asked:
            asked = True
            return call("returns_read", order_id="c1")
        return await agent.complete(messages)

    made = await check_call(agent, run, RETURNS)
    arm = await rerun(replace(agent, complete=complete), run, made, CHECKS, repeats=1)
    assert arm == Arm(("ESCALATE",))
