"""Closest lattice point from a finite nearest-plane witness."""
from .babai import nearest_plane
from .constraints import Constraints
from .coordinates import combine
from .objective import distance
from .prepare import prepare
from .search import enumerate_ball


def nearest(problem, *, max_nodes=100000, reduction=True):
    space = prepare(problem, reduction)
    seed = nearest_plane(space.gs, space.projection)
    radius2 = distance(problem, combine(space.reduction.basis.columns, seed))
    return enumerate_ball(space, radius2, Constraints(), max_nodes, 1)
