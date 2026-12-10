"""Independent finite Cartesian reference for small original-coordinate boxes."""
from itertools import product
from math import prod
from .constraints import Constraints
from .coordinates import combine
from .objective import distance
from .ranking import Point


def box_reference(problem, ranges, *, constraints=Constraints(), max_points=100000):
    ranges = tuple(ranges)
    constraints.validate(problem.basis.rank)
    if len(ranges) != problem.basis.rank or any(not isinstance(r, range) for r in ranges):
        raise ValueError('one integer range per coordinate required')
    if prod(map(len, ranges)) > max_points:
        raise ValueError('reference box exceeds point budget')
    points = []
    for coefficients in product(*ranges):
        if constraints.accepts(coefficients):
            position = combine(problem.basis.columns, coefficients)
            points.append(Point(distance(problem, position), coefficients, position))
    return tuple(sorted(points))
