import asyncio
import json
from dataclasses import replace
from random import Random

import pytest
from helpers import NOTES, RETURNS, call, case, shop_agent, shop_tool

from contrascope import ToolFailed, Verdict, audit
from contrascope.transcript import made_calls

CASES = [case(f"c{n}", hold=n % 2 == 0) for n in range(1, 61)]


async def no_returns(case, tool, args):
    if tool == "returns_read":
        raise ToolFailed("timeout")
    return await shop_tool(case, tool, args)


def made(messages) -> set[str]:
    return {c.tool for c in made_calls(messages)}


async def test_the_report_ranks_the_checks():
    report = await audit(shop_agent(), CASES, [NOTES, RETURNS])
    notes, returns = report.checks
    assert (returns.skipped, returns.possible) == (60, 60)
    assert (returns.across, returns.within) == (0.5, 0.0)
    assert returns.judgement.verdict is Verdict.MATTERS
    assert notes.judgement.verdict is Verdict.DOES_NOT_MATTER
    lines = report.table().splitlines()
    assert lines[0] == (
        "| Check | Skipped | Tested | Check and placebo differ "
        "| Same kind differs | Effect | Result |"
    )
    assert lines[2].startswith("| returns_read | 60 of 60 | 60 | 50% | 0% | +50 points (")
    assert lines[3] == (
        "| notes_read | 60 of 60 | 60 | 0% | 0% | +0 points (+0 to +0) | does not matter |"
    )
    assert "returns_read: right decisions 100% with the check, 50% with the placebo." in lines
    assert lines[-2:] == [
        "60 runs, 0 without a decision, 0 failed.",
        "900 re-runs, 0 without a decision, 0 failed.",
    ]


async def test_an_agent_that_checks_is_not_rerun():
    report = await audit(shop_agent(skips=False), CASES, [RETURNS])
    assert report.checks[0].skipped == 0
    assert report.probes == ()
    assert report.table().splitlines()[2] == "| returns_read | 0 of 60 | 0 | - | - | - | - |"


async def test_a_failed_check_is_not_a_skipped_one():
    report = await audit(shop_agent(skips=False, run_tool=no_returns), CASES, [RETURNS])
    assert (report.checks[0].failed, report.checks[0].skipped) == (60, 0)
    assert "returns_read: tried and failed in 60 runs." in report.table().splitlines()


async def test_a_lost_comparison_is_shown():
    report = await audit(shop_agent(run_tool=no_returns), CASES, [RETURNS])
    assert report.checks[0].lost == 60
    assert report.checks[0].judgement.verdict is Verdict.UNCLEAR
    assert report.errors[0] == "c1: returns_read failed"
    assert "returns_read: 60 of 60 comparisons were lost." in report.table().splitlines()


async def test_a_model_error_keeps_the_other_results():
    agent = shop_agent()

    async def complete(messages):
        if messages[0]["content"] == "Refund for c7?":
            raise RuntimeError("overloaded")
        return await agent.complete(messages)

    report = await audit(replace(agent, complete=complete), CASES, [RETURNS])
    assert report.failed_runs == 1
    assert report.checks[0].possible == 59
    assert report.errors == ("c7: RuntimeError: overloaded",)


async def test_an_error_in_a_check_definition_keeps_the_other_results():
    def args(run):
        if run.case.id == "c7":
            raise KeyError("typo")
        return {}

    report = await audit(shop_agent(), CASES, [replace(RETURNS, args=args)])
    assert report.failed_runs == 1
    assert report.errors == ("c7: KeyError: 'typo'",)


async def test_undecided_runs_are_counted_apart():
    agent = shop_agent()

    async def complete(messages):
        if messages[0]["content"] == "Refund for c7?":
            return {"role": "assistant", "content": "I am not sure."}
        return await agent.complete(messages)

    report = await audit(replace(agent, complete=complete), CASES, [RETURNS])
    assert report.undecided == 1
    assert report.checks[0].possible == 59
    assert report.failed_runs == 0


async def test_the_placebo_group_is_shared():
    agent, calls = shop_agent(), 0

    async def complete(messages):
        nonlocal calls
        calls += 1
        return await agent.complete(messages)

    await audit(replace(agent, complete=complete), CASES[:1], [RETURNS, NOTES])
    assert calls == 2 + 5 + 5 + 5  # the recording, the placebo, one group for each check


def habit(choose):
    """An agent that, once it has read the order, makes the checks that `choose` names."""
    agent = shop_agent()

    async def complete(messages):
        tools, order = made(messages), messages[0]["content"][11:-1]
        wanted = choose(tools) if "order_read" in tools else []
        if not wanted:
            return await agent.complete(messages)
        blocks = [call(tool, order_id=order)["content"][0] for tool in wanted]
        return {"role": "assistant", "content": blocks}

    return replace(agent, complete=complete)


MANY = [case(f"c{n}", hold=n % 2 == 0) for n in range(160)]


async def test_a_check_that_the_agent_often_makes_itself_still_shows_its_effect():
    random = Random(0)
    agent = habit(
        lambda tools: (
            ["returns_read"] if "returns_read" not in tools and random.random() < 0.6 else []
        )
    )
    report = await audit(agent, MANY, [RETURNS])
    returns = report.checks[0]
    assert 45 <= returns.skipped <= 85
    assert returns.judgement.verdict is Verdict.MATTERS
    assert returns.judgement.mean == pytest.approx(0.5, abs=0.15)
    assert returns.skipped_again == pytest.approx(0.4, abs=0.1)
    assert "The effect is scaled to the runs that skip it." in report.table()


async def test_a_check_that_leads_to_another_one_matters():
    agent = habit(
        lambda tools: (
            ["returns_read"] if "notes_read" in tools and "returns_read" not in tools else []
        )
    )
    notes = (await audit(agent, CASES, [NOTES, RETURNS])).checks[0]
    assert notes.judgement.verdict is Verdict.MATTERS


async def test_a_useless_check_does_not_matter_if_it_comes_with_a_useful_one():
    random = Random(0)
    agent = habit(
        lambda tools: (
            ["returns_read", "notes_read"]
            if "returns_read" not in tools and random.random() < 0.5
            else []
        )
    )
    returns, notes = (await audit(agent, MANY, [RETURNS, NOTES])).checks
    assert returns.judgement.verdict is Verdict.MATTERS
    assert notes.judgement.verdict is not Verdict.MATTERS


async def test_an_agent_that_always_checks_when_run_again_is_unclear():
    agent, first = shop_agent(), True

    async def complete(messages):
        nonlocal first
        if "order_read" in made(messages) and "returns_read" not in made(messages) and not first:
            return call("returns_read", order_id="c1")
        reply = await agent.complete(messages)
        first = first and reply["content"][0]["name"] != "close_case"
        return reply

    report = await audit(replace(agent, complete=complete), CASES[:1], [RETURNS])
    returns = report.checks[0]
    assert (returns.skipped_again, returns.lost) == (0.0, 0)
    assert returns.judgement.verdict is Verdict.UNCLEAR
    assert (
        "returns_read: the agent made this check itself in 100% of the re-runs with the placebo."
        in report.table()
    )


async def test_failed_reruns_are_counted():
    agent, calls = shop_agent(), 0

    async def complete(messages):
        nonlocal calls
        calls += 1
        if calls == 4:  # the second re-run with the placebo
            raise RuntimeError("overloaded")
        return await agent.complete(messages)

    report = await audit(replace(agent, complete=complete), CASES[:1], [RETURNS])
    assert (report.reruns, report.undecided_reruns, report.failed_reruns) == (10, 0, 1)
    assert report.table().endswith("10 re-runs, 0 without a decision, 1 failed.")


async def test_probe_at_most_takes_the_first_cases():
    report = await audit(shop_agent(), CASES, [RETURNS], probe_at_most=5)
    assert [probe.case.id for probe in report.probes] == ["c1", "c2", "c3", "c4", "c5"]
    assert report.checks[0].skipped == 60


async def test_no_more_than_at_once_run_together():
    agent, running, most = shop_agent(), 0, 0

    async def complete(messages):
        nonlocal running, most
        running += 1
        most = max(most, running)
        await asyncio.sleep(0)
        running -= 1
        return await agent.complete(messages)

    await audit(replace(agent, complete=complete), CASES, [RETURNS], at_once=5)
    assert most == 5


async def test_without_truth_nothing_is_called_right():
    cases = [replace(CASES[0], truth=None), *CASES[1:]]
    report = await audit(shop_agent(), cases, [RETURNS])
    assert report.checks[0].right_with_check is None
    assert report.checks[0].right_with_placebo is None
    assert "right decisions" not in report.table()


@pytest.mark.parametrize(
    ("cases", "checks", "options"),
    [
        ([CASES[0], CASES[0]], [RETURNS], {}),
        (CASES, [RETURNS, RETURNS], {}),
        (CASES, [RETURNS], {"repeats": 1}),
        (CASES, [RETURNS], {"at_once": 0}),
    ],
)
async def test_what_cannot_work_is_refused(cases, checks, options):
    with pytest.raises(ValueError):
        await audit(shop_agent(), cases, checks, **options)


async def test_json_leaves_out_the_case_data():
    report = await audit(shop_agent(), CASES[:2], [RETURNS])
    data = json.loads(report.to_json())
    assert data["probes"][0]["case"] == {
        "id": "c1",
        "opening": "Refund for c1?",
        "truth": "APPROVE",
    }
    assert data["checks"][0]["judgement"]["verdict"] == "unclear"


async def test_reruns_that_never_decide_are_lost():
    agent, first = shop_agent(), True

    async def complete(messages):
        nonlocal first
        reply = await agent.complete(messages)
        if reply["content"][0]["name"] == "close_case" and not first:
            return {"role": "assistant", "content": "I am not sure."}
        first = first and reply["content"][0]["name"] != "close_case"
        return reply

    report = await audit(replace(agent, complete=complete), CASES[:1], [RETURNS])
    assert report.checks[0].lost == 1
    assert (report.reruns, report.undecided_reruns) == (5, 5)
    assert report.errors == ("c1: returns_read: fewer than two decisions",)


async def test_an_error_during_the_reruns_keeps_the_other_check():
    def args(run):
        if "returns_read" in {c.tool for c in run.calls}:
            raise KeyError("typo")
        return {"order_id": run.case.id}

    report = await audit(shop_agent(), CASES[:1], [NOTES, replace(RETURNS, args=args)])
    assert [check.lost for check in report.checks] == [0, 1]
    assert report.errors == ("c1: KeyError: 'typo'",)
