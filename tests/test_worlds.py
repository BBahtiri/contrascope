import json

import pytest
from helpers import call

from bench.worlds import ALERTS, REFUNDS
from contrascope.model import Run, ToolFailed
from contrascope.transcript import Call, with_call

WORLDS = pytest.mark.parametrize("world", [REFUNDS, ALERTS], ids=lambda world: world.name)
USEFUL = {"refunds": "return_hold", "alerts": "injected_code"}
FIRST = {"refunds": ("order_read", "order_id"), "alerts": ("alert_read", "alert_id")}


async def after_the_first_read(world, case) -> Run:
    tool, name = FIRST[world.name]
    args = {name: case.id}
    read = Call(tool, args, await world.run_tool(case, tool, args))
    start = [{"role": "user", "content": case.opening}]
    return Run(case, tuple(with_call(start, read)), None)


@WORLDS
def test_half_of_the_cases_have_the_hidden_problem(world):
    cases = world.cases("short", 40)
    assert len(cases) == 40
    assert [case.truth for case in cases].count("ESCALATE") == 20


@WORLDS
def test_more_cases_start_with_the_same_cases(world):
    assert world.cases("short", 80)[:40] == world.cases("short", 40)


@WORLDS
def test_no_case_is_used_by_two_prompts(world):
    assert list(world.prompts) == ["short", "hurried", "full"]
    ids = [case.id for prompt in world.prompts for case in world.cases(prompt, 80)]
    assert len(set(ids)) == 240


@WORLDS
async def test_the_useful_check_shows_the_truth(world):
    for case in world.cases("short", 10):
        args = world.useful.args(await after_the_first_read(world, case))
        result = json.loads(await world.run_tool(case, world.useful.tool, args))
        assert result[USEFUL[world.name]] is (case.truth == "ESCALATE")


@WORLDS
async def test_the_other_reads_do_not_show_the_truth(world):
    good, bad = world.cases("short", 2)
    run = await after_the_first_read(world, bad)
    assert '"return_hold"' not in str(run.prefix) and '"injected_code"' not in str(run.prefix)
    for case in (good, bad):
        run = await after_the_first_read(world, case)
        result = await world.run_tool(case, world.useless.tool, world.useless.args(run))
        assert "true" not in result


def test_the_host_is_unknown_before_the_alert_is_read():
    case = ALERTS.cases("short", 1)[0]
    run = Run(case, ({"role": "user", "content": case.opening},), None)
    assert ALERTS.useful.args(run) is None
    assert ALERTS.useless.args(run) is None


def test_the_decision_is_read_from_the_closing_call():
    assert REFUNDS.decide(call("close_case", order_id="1001", decision="APPROVE")) == "APPROVE"
    assert ALERTS.decide(call("close_alert", alert_id="1001", decision="BENIGN")) == "BENIGN"
    assert REFUNDS.decide(call("order_read", order_id="1001")) is None


@WORLDS
async def test_unknown_records_and_tools_fail(world):
    case = world.cases("short", 1)[0]
    tool, name = FIRST[world.name]
    with pytest.raises(ToolFailed):
        await world.run_tool(case, tool, {name: "9999"})
    with pytest.raises(ToolFailed):
        await world.run_tool(case, "no_such_tool", {name: case.id})


@WORLDS
def test_every_tool_is_described_without_saying_when_to_use_it(world):
    for tool in world.tools:
        assert tool["description"].count(".") == 1
        assert not {"when", "before", "always", "must"} & set(tool["description"].lower().split())
