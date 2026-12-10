"""Express lattice squared distances on a shared, lossless integer scale."""
from math import lcm
from .numbers import rational


def scaled_distances(values):
    entries = tuple(map(rational, values))
    scale = lcm(*(x.denominator for x in entries))
    return scale, tuple(int(x * scale) for x in entries)
