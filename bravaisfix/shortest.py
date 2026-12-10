"""Shortest nonzero vector using the best basis column as a finite upper bound."""
from .bounded import bounded
from .constraints import Constraints
from .problem import Problem


def shortest(basis, *, metric=None, max_nodes=100000):
    problem = Problem(basis, (0,) * basis.ambient, metric)
    radius2 = min(problem.metric.dot(column, column) for column in basis.columns)
    return bounded(problem, radius2, constraints=Constraints(exclude_zero=True), limit=1, max_nodes=max_nodes)
