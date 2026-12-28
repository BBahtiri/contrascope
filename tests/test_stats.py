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
        (("E", None, "A"), ("A", "A", None), 0.5, 0.5),
    ],
)
def test_compare(check, placebo, across, within):
    comparison = compare(check, placebo)
    assert comparison.across == pytest.approx(across)
    assert comparison.within == pytest.approx(within)
    assert comparison.effect == pytest.approx(across - within)


def test_one_decision_is_not_enough():
    assert compare(("E", None), ("A", "A")) is None
    assert compare(("A", "A"), ("E", None)) is None


@pytest.mark.parametrize(
    ("effects", "expected"),
    [
        ([], Verdict.UNCLEAR),
        ([1.0] * 19, Verdict.UNCLEAR),
        ([1.0] * 20, Verdict.MATTERS),
        ([0.0] * 29, Verdict.UNCLEAR),
        ([0.0] * 30, Verdict.DOES_NOT_MATTER),
        ([1.0] + [0.0] * 19, Verdict.UNCLEAR),
        ([-1.0] * 30, Verdict.DOES_NOT_MATTER),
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
