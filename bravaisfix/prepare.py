"""Construct exact enumeration state with or without basis reduction."""
from dataclasses import dataclass
from .coordinates import identity
from .orthogonal import decompose
from .projection import project
from .reduce import Reduction, reduce_basis


@dataclass(frozen=True)
class SearchSpace:
    reduction: Reduction
    gs: object
    projection: object


def prepare(problem, reduction=True):
    basis = problem.basis
    reduced = reduce_basis(basis, problem.metric) if reduction else Reduction(
        basis, identity(basis.rank), 0, 0, False)
    gs = decompose(reduced.basis, problem.metric)
    return SearchSpace(reduced, gs, project(problem, gs))
