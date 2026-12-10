"""Weighted Gram–Schmidt with exact basis dependency detection."""
from dataclasses import dataclass
from fractions import Fraction
from .vector import subtract


@dataclass(frozen=True)
class Orthogonal:
    vectors: tuple
    norms: tuple
    mu: tuple


def decompose(basis, metric):
    vectors, norms, coefficients = [], [], []
    for column in basis.columns:
        row = tuple(Fraction(metric.dot(column, vector), norm)
                    for vector, norm in zip(vectors, norms))
        remaining = column
        for coefficient, previous in zip(row, vectors):
            remaining = subtract(remaining, previous, coefficient)
        norm = metric.dot(remaining, remaining)
        if norm == 0:
            raise ValueError('linearly dependent integer basis')
        vectors.append(remaining)
        norms.append(norm)
        coefficients.append(row)
    return Orthogonal(tuple(vectors), tuple(norms), tuple(coefficients))
