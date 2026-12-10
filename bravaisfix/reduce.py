"""Exact LLL reduction with a valid partial result at the work limit."""
from dataclasses import dataclass
from fractions import Fraction
from .basis import Basis
from .coordinates import identity
from .numbers import nearest_integer, rational
from .orthogonal import decompose
from .vector import subtract


@dataclass(frozen=True)
class Reduction:
    basis: Basis
    transform: tuple
    passes: int
    swaps: int
    complete: bool


def reduce_basis(basis, metric, delta=Fraction(3, 4), max_passes=1000):
    delta = rational(delta)
    if not Fraction(1, 4) < delta < 1 or type(max_passes) is not int or max_passes < 0:
        raise ValueError('invalid reduction controls')
    columns = list(basis.columns)
    change = list(identity(basis.rank))
    gs = decompose(basis, metric)
    k, passes, swaps = 1, 0, 0
    while k < basis.rank and passes < max_passes:
        passes += 1
        for j in range(k - 1, -1, -1):
            coefficient = nearest_integer(gs.mu[k][j])
            if coefficient:
                columns[k] = subtract(columns[k], columns[j], coefficient)
                change[k] = subtract(change[k], change[j], coefficient)
                gs = decompose(Basis(columns), metric)
        if gs.norms[k] >= (delta - gs.mu[k][k-1] ** 2) * gs.norms[k-1]:
            k += 1
        else:
            columns[k], columns[k-1] = columns[k-1], columns[k]
            change[k], change[k-1] = change[k-1], change[k]
            swaps += 1
            gs = decompose(Basis(columns), metric)
            k = max(1, k - 1)
    return Reduction(Basis(columns), tuple(change), passes, swaps, k == basis.rank)
