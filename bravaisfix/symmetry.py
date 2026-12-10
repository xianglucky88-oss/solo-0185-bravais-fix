"""Identify physical opposite pairs among closed-ball solutions."""
from .bounded import bounded
from .constraints import Constraints
from .problem import Problem


def opposite_pairs(basis, radius2, max_nodes=100000):
    origin = Problem(basis, (0,) * basis.ambient)
    result = bounded(origin, radius2, constraints=Constraints(exclude_zero=True), max_nodes=max_nodes)
    index = {point.coefficients: point for point in result.candidates}
    pairs = []
    for key, point in index.items():
        opposite = tuple(-x for x in key)
        if key < opposite and opposite in index:
            pairs.append((point, index[opposite]))
    return tuple(pairs), result.certificate
