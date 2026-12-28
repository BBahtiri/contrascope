"""How large is the effect of a check, and is it large enough to say so?"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from itertools import combinations, product
from math import ceil, floor
from random import Random
from statistics import fmean

SMALLEST = 0.05  # the smallest effect that counts
CASES_TO_MATTER = 20
CASES_TO_NOT_MATTER = 60


@dataclass(frozen=True)
class Comparison:
    """How often two decisions differ, over all pairs.

    `across` takes one run with the check and one with the placebo. `within` takes two runs of the
    same kind, which differ only because the model varies.
    """

    across: float
    within: float

    @property
    def effect(self) -> float:
        return self.across - self.within


def compare(check: Sequence[str | None], placebo: Sequence[str | None]) -> Comparison | None:
    """None if one side has fewer than two decisions.

    The decision of the recorded run is not used as the yardstick. It is a single draw: for an
    agent that is 50/50, the effect of even a perfect check would cancel to zero.
    """
    one = [decision for decision in check if decision is not None]
    other = [decision for decision in placebo if decision is not None]
    if min(len(one), len(other)) < 2:
        return None
    across = fmean(a != b for a, b in product(one, other))
    within = fmean(fmean(a != b for a, b in combinations(side, 2)) for side in (one, other))
    return Comparison(across, within)


class Verdict(StrEnum):
    MATTERS = "matters"
    DOES_NOT_MATTER = "does not matter"
    UNCLEAR = "unclear"


@dataclass(frozen=True)
class Judgement:
    cases: int
    mean: float | None  # None without cases, like low and high
    low: float | None
    high: float | None
    verdict: Verdict


def judge(
    effects: Sequence[float],
    *,
    both_skip: Sequence[float] | None = None,
    checks: int = 1,
    smallest: float = SMALLEST,
    resamples: int = 10_000,
    seed: int = 0,
) -> Judgement:
    """Bootstrap over cases. With more checks the interval gets wider, so luck finds nothing.

    An agent that skipped a check once may make it itself when it runs again. If it skips the
    check again with probability s, only s squared of the effect is seen, because both runs of a
    pair must skip it. `both_skip` holds an estimate of s squared for each case, and the effect is
    divided by it. A case with 0 says nothing about the check and does not count as evidence.
    """
    weights = [1.0] * len(effects) if both_skip is None else both_skip
    pairs = list(zip(effects, weights, strict=True))
    if not any(weights):
        return Judgement(len(pairs), None, None, None, Verdict.UNCLEAR)
    draw = Random(seed).choices
    means = sorted(_scaled(draw(pairs, k=len(pairs))) for _ in range(resamples))
    level = 1 - 0.05 / checks
    low = means[floor((1 - level) / 2 * resamples)]
    high = means[ceil((1 + level) / 2 * resamples) - 1]
    mean = _scaled(pairs)
    telling = sum(weight > 0 for weight in weights)
    verdict = Verdict.UNCLEAR
    if telling >= CASES_TO_MATTER and low > 0 and mean >= smallest:
        verdict = Verdict.MATTERS
    elif telling >= CASES_TO_NOT_MATTER and high < smallest:
        verdict = Verdict.DOES_NOT_MATTER
    return Judgement(len(pairs), mean, low, high, verdict)


def _scaled(pairs: Sequence[tuple[float, float]]) -> float:
    effect = sum(effect for effect, _ in pairs)
    weight = sum(weight for _, weight in pairs)
    if abs(effect) >= weight:  # no effect is larger than 1
        return float((effect > 0) - (effect < 0))
    return effect / weight
