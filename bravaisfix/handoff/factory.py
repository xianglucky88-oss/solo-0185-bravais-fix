"""Adapters from the existing exact lattice search to handoff codewords."""

from __future__ import annotations

from fractions import Fraction
from typing import Sequence

from ..basis import Basis
from ..bounded import bounded
from ..constraints import Constraints
from ..metric import Metric
from ..nearest import nearest
from ..problem import Problem
from .model import Codeword, Declaration, UpdateSequence


def codewords_from_points(
    basis,
    points: Sequence,
    *,
    prefix: str = "lattice",
) -> tuple[Codeword, ...]:
    """Convert ranked :class:`bravaisfix.ranking.Point` candidates to codewords."""
    result: list[Codeword] = []
    seen: set[tuple[int, ...]] = set()
    for index, point in enumerate(points):
        coefficients = tuple(point.coefficients)
        if coefficients in seen:
            continue
        seen.add(coefficients)
        vector = tuple(Fraction(x) for x in point.ambient)
        result.append(
            Codeword(
                coefficients=coefficients,
                vector=vector,
                code_id=f"{prefix}-{index}:{','.join(map(str, coefficients))}",
            )
        )
    return tuple(result)


def codewords_within(
    problem: Problem,
    radius2,
    *,
    constraints: Constraints | None = None,
    limit: int | None = None,
    max_nodes: int = 100000,
):
    """Enumerate published candidate codewords in the original lattice/metric."""
    report = bounded(
        problem,
        radius2,
        constraints=constraints or Constraints(),
        limit=limit,
        max_nodes=max_nodes,
    )
    return codewords_from_points(
        problem.basis, report.candidates, prefix="ball"
    ), report


def nearest_codeword(problem: Problem, *, max_nodes: int = 100000) -> Codeword:
    """Return the single-round nearest lattice codeword from the legacy query."""
    report = nearest(problem, max_nodes=max_nodes)
    if not report.candidates:
        raise RuntimeError("nearest lattice search returned no candidate")
    return codewords_from_points(problem.basis, report.candidates[:1], prefix="nearest")[0]


def three_round_demo_declaration() -> Declaration:
    """Small exact hedge instance with two declared cuts: after rounds 1 and 2."""
    basis = Basis(((1,),))
    metric = Metric((1,))
    c = lambda value: Codeword.from_coefficients(basis, (value,), f"c{value}")
    sequences = (
        UpdateSequence("A", ((Fraction(0),), (Fraction(10),), (Fraction(0),))),
        UpdateSequence("B", ((Fraction(0),), (Fraction(-2),), (Fraction(0),))),
    )
    codewords = (
        (c(0), c(1), c(2), c(3), c(4)),
        (c(0),),
        (c(0),),
    )
    return Declaration(
        basis=basis,
        metric=metric,
        initial_reconstruction=(Fraction(0),),
        initial_reference=(Fraction(0),),
        sequences=sequences,
        codewords=codewords,
        bounds2=(Fraction(16), Fraction(36), Fraction(36)),
        cut_points=(1, 2),
        declaration_id="three-round-cut-demo",
    )
