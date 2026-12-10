"""Insert candidates in certified distance and original-coordinate order."""
from dataclasses import dataclass
from fractions import Fraction


@dataclass(frozen=True, order=True)
class Point:
    distance: Fraction
    coefficients: tuple
    ambient: tuple


def retain(candidates, point, limit):
    from bisect import insort
    insort(candidates, point)
    if limit is not None and len(candidates) > limit:
        candidates.pop()
