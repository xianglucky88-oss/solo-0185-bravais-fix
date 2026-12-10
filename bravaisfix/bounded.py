"""User-facing closed-ball and bounded top-k enumeration."""
from .constraints import Constraints
from .numbers import rational
from .prepare import prepare
from .search import enumerate_ball


def bounded(problem, radius2, *, constraints=Constraints(), limit=None, max_nodes=100000, reduction=True):
    radius2 = rational(radius2)
    if radius2 < 0 or (limit is not None and (type(limit) is not int or limit < 1)):
        raise ValueError('invalid radius or result limit')
    constraints.validate(problem.basis.rank)
    return enumerate_ball(prepare(problem, reduction), radius2, constraints, max_nodes, limit)
