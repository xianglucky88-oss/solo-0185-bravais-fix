"""Separate in-span coordinates and irreducible ambient error."""
from dataclasses import dataclass
from fractions import Fraction


@dataclass(frozen=True)
class Projection:
    centers: tuple
    residual: Fraction


def project(problem, gs):
    metric, target = problem.metric, problem.target
    centers = tuple(Fraction(metric.dot(target, vector), norm)
                    for vector, norm in zip(gs.vectors, gs.norms))
    residual = metric.dot(target, target) - sum(c*c*n for c, n in zip(centers, gs.norms))
    return Projection(centers, residual)
