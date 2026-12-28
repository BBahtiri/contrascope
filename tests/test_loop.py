from dataclasses import replace

import pytest
from helpers import call, case, shop_agent, shop_tool

from contrascope.loop import play, record
from contrascope.model import ToolFailed


async def test_the_run_stops_before_the_decision():
    run = await record(shop_agent(), case("c1", hold=True))
    assert run.decision == "APPROVE"
    assert [c.tool for c in run.calls] == ["order_read"]
    assert run.prefix[-1]["role"] == "user"


async def test_an_agent_that_never_decides_is_stopped():
    calls = 0

    async def complete(messages):
        nonlocal calls
        calls += 1
        return call("order_read", order_id="x")

    run = await record(replace(shop_agent(), complete=complete), case("c1", hold=True))
    assert run.decision is None
    assert calls == 12
    calls = 0
    await record(replace(shop_agent(), complete=complete, max_steps=3), case("c1", hold=True))
    assert calls == 3


async def test_a_reply_without_a_call_or_decision_ends_the_run():
    async def complete(messages):
        return {"role": "assistant", "content": "I am not sure."}

    run = await record(replace(shop_agent(), complete=complete), case("c1", hold=True))
    assert run.decision is None
    assert run.prefix == ({"role": "user", "content": "Refund for c1?"},)


async def test_a_failing_tool_is_reported_to_the_agent():
    async def broken(case, tool, args):
        if tool == "returns_read":
            raise ToolFailed("timeout")
        return await shop_tool(case, tool, args)

    run = await record(shop_agent(skips=False, run_tool=broken), case("c1", hold=True))
    assert [(c.tool, c.ok) for c in run.calls] == [("order_read", True), ("returns_read", False)]
    assert run.calls[-1].result == "timeout"
    assert run.decision == "APPROVE"


async def test_play_does_not_change_its_start():
    start = [{"role": "user", "content": "Refund for c1?"}]
    run = await play(shop_agent(), case("c1", hold=True), start)
    assert len(start) == 1
    assert len(run.prefix) == 3


async def test_every_call_in_one_reply_gets_its_result():
    seen = []

    async def complete(messages):
        seen.append(messages)
        if len(messages) > 1:
            return call("close_case", decision="APPROVE")
        order, notes = call("order_read", order_id="c1"), call("notes_read", order_id="c1")
        return {"role": "assistant", "content": [*order["content"], *notes["content"]]}

    run = await record(replace(shop_agent(), complete=complete), case("c1", hold=True))
    assert [c.tool for c in run.calls] == ["order_read", "notes_read"]
    asked, answered = seen[1][1]["content"], seen[1][2]["content"]
    assert [block["tool_use_id"] for block in answered] == [block["id"] for block in asked]


@pytest.mark.parametrize("wrong", [False, 20])
async def test_a_decision_must_be_a_text(wrong):
    agent = replace(shop_agent(), decide=lambda reply: wrong)
    with pytest.raises(TypeError, match="decide must return a text or None, not"):
        await record(agent, case("c1", hold=True))
