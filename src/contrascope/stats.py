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
MOST_VARIED = 0.8  # above this, two re-runs almost never agree and no effect can be seen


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
    """None if one side has fewer than two re-runs. Stopping without a decision is an outcome too.

    The decision of the recorded run is not used as the yardstick. It is a single draw: for an
    agent that is 50/50, the effect of even a perfect check would cancel to zero.
    """
    if min(len(check), len(placebo)) < 2:
        return None
    across = fmean(a != b for a, b in product(check, placebo))
    within = fmean(fmean(a != b for a, b in combinations(side, 2)) for side in (check, placebo))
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
    """Bootstrap over cases. With more checks the range gets wider, so luck finds nothing.

    An agent that skipped a check once may make it itself when it runs again, and then the two
    sides look alike. So the effect that is seen is only a lower limit. `both_skip` is the share of
    placebo pairs in which both re-runs skip the check again. The other pairs could hide an effect
    of up to 1, which gives the upper limit. "Matters" needs the lower limit and "does not matter"
    the upper one.
    """
    cases = len(effects)
    if not cases:
        return Judgement(0, None, None, None, Verdict.UNCLEAR)

    def limits(values: Sequence[float]) -> tuple[float, float]:
        draw = Random(seed).choices
        means = sorted(fmean(draw(values, k=cases)) for _ in range(resamples))
        level = 1 - 0.05 / checks
        low = means[floor((1 - level) / 2 * resamples)]
        return low, means[ceil((1 + level) / 2 * resamples) - 1]

    mean, (low, high) = fmean(effects), limits(effects)
    most = high
    if both_skip is not None and min(both_skip) < 1:
        both = zip(effects, both_skip, strict=True)
        most = limits([effect + 1 - share for effect, share in both])[1]
    verdict = Verdict.UNCLEAR
    if cases >= CASES_TO_MATTER and low > 0 and mean >= smallest:
        verdict = Verdict.MATTERS
    elif cases >= CASES_TO_NOT_MATTER and most < smallest:
        verdict = Verdict.DOES_NOT_MATTER
    return Judgement(cases, mean, low, high, verdict)
