"""Compare ambient distance against the projected search distance components."""
from .objective import distance
from .prepare import prepare


def decompose_distance(problem, point):
    space = prepare(problem, False)
    outside = space.projection.residual
    return {'inside2': distance(problem, point) - outside, 'outside2': outside}
