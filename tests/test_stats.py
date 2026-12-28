from random import Random

import pytest

from contrascope.stats import Verdict, compare, judge


@pytest.mark.parametrize(
    ("check", "placebo", "across", "within"),
    [
        ("EEEEE", "AAAAA", 1.0, 0.0),
        ("AAAAA", "AAAAA", 0.0, 0.0),
        ("EEEEE", "AEAEA", 0.6, 0.3),
        ("EAEAA", "EAEAA", 0.48, 0.6),  # pure noise may fall below zero
        (("E", None, "E"), ("E", "E", "E"), 1 / 3, 1 / 3),  # None: it stopped without a decision
    ],
)
def test_compare(check, placebo, across, within):
    comparison = compare(check, placebo)
    assert comparison.across == pytest.approx(across)
    assert comparison.within == pytest.approx(within)
    assert comparison.effect == pytest.approx(across - within)


def test_one_rerun_is_not_enough():
    assert compare(("E",), ("A", "A")) is None
    assert compare(("A", "A"), ("E",)) is None


@pytest.mark.parametrize(
    ("effects", "expected"),
    [
        ([], Verdict.UNCLEAR),
        ([1.0] * 19, Verdict.UNCLEAR),
        ([1.0] * 20, Verdict.MATTERS),
        ([0.0] * 59, Verdict.UNCLEAR),
        ([0.0] * 60, Verdict.DOES_NOT_MATTER),
        ([1.0] + [0.0] * 19, Verdict.UNCLEAR),
        ([-1.0] * 60, Verdict.DOES_NOT_MATTER),
        ([0.04] * 60, Verdict.DOES_NOT_MATTER),  # above zero, but too small to count
        ([1.0] * 2 + [0.0] * 58, Verdict.UNCLEAR),  # the mean is below 5 points, the range is not
    ],
)
def test_verdict(effects, expected):
    assert judge(effects).verdict is expected


def test_the_same_input_gives_the_same_interval():
    effects = [1.0, 0.0, 0.4, 0.2] * 8
    assert judge(effects) == judge(effects)
    assert judge(effects).mean == pytest.approx(0.4)


def test_more_checks_widen_the_interval():
    effects = [1.0, 0.0, 0.4, 0.2] * 8
    assert judge(effects, checks=10).low < judge(effects).low


def five(random: Random, share: float) -> list[str]:
    return ["E" if random.random() < share else "A" for _ in range(5)]


def test_a_check_without_effect_rarely_matters():
    random = Random(1)
    wrong = 0
    for _ in range(200):
        effects = [compare(five(random, 0.3), five(random, 0.3)).effect for _ in range(20)]
        wrong += judge(effects, resamples=500).verdict is Verdict.MATTERS
    assert wrong <= 12


def test_a_check_that_settles_an_undecided_agent_matters():
    random = Random(1)
    effects = [compare("EEEEE", five(random, 0.5)).effect for _ in range(40)]
    assert judge(effects).verdict is Verdict.MATTERS


def test_the_range_covers_95_percent():
    found = judge([1.0] * 50 + [0.0] * 50)
    assert (found.low, found.high) == (0.4, 0.6)


def test_a_check_the_agent_may_make_itself_is_never_called_harmless():
    # It turns 100 of 300 cases, but there the agent makes it in 80% of the re-runs.
    turned = [0.04] * 100 + [0.0] * 200
    assert judge(turned, both_skip=[0.04] * 100 + [1.0] * 200).verdict is Verdict.UNCLEAR
    assert judge([0.0] * 80, both_skip=[0.0] * 80).verdict is Verdict.UNCLEAR
    assert judge([0.0] * 80, both_skip=[1.0] * 80).verdict is Verdict.DOES_NOT_MATTER


def test_a_few_turned_cases_do_not_speak_for_the_others():
    # It turns 6 of 256 cases. In the others the agent nearly always makes it itself.
    effects = [1.0] * 6 + [0.0] * 250
    assert judge(effects, both_skip=[1.0] * 6 + [0.01] * 250).verdict is Verdict.UNCLEAR
