"""Shift observations by a known lattice point and restore the coordinates."""
from .coordinates import combine
from .nearest import nearest
from .problem import Problem
from .ranking import Point
from .vector import subtract


def solve_offset(problem, offset, max_nodes=100000):
    offset = tuple(offset)
    if any(type(x) is not int for x in offset):
        raise TypeError('offset must be integral')
    shift = combine(problem.basis.columns, offset)
    shifted = Problem(problem.basis, subtract(problem.target, shift), problem.metric)
    result = nearest(shifted, max_nodes=max_nodes)
    points = tuple(Point(p.distance, subtract(p.coefficients, offset, -1), subtract(p.ambient, shift, -1))
                   for p in result.candidates)
    return points, result.certificate
