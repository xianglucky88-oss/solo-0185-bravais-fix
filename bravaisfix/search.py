"""Branch and bound in the orthogonal frame; emit original-coordinate candidates."""
from .budget import Budget
from .center import center
from .certificate import Certificate, SearchResult
from .coordinates import combine
from .frontier import closest_first
from .numbers import integer_interval
from .ranking import Point, retain


def enumerate_ball(space, radius2, constraints, max_nodes, limit=None):
    reduction, gs, projected = space.reduction, space.gs, space.projection
    candidates, suffix = [], [0] * len(gs.norms)
    budget = Budget(max_nodes)
    bound, accepted, unvisited = radius2, 0, None

    def visit(level, partial):
        nonlocal bound, accepted, unvisited
        midpoint = center(gs, projected, suffix, level)
        interval = integer_interval(midpoint, (bound - partial) / gs.norms[level])
        for integer in closest_first(interval, midpoint):
            distance2 = partial + (integer - midpoint)**2 * gs.norms[level]
            if distance2 > bound:
                break
            if not budget.enter():
                unvisited = distance2 if unvisited is None else min(unvisited, distance2)
                return False
            suffix[level] = integer
            if level:
                if not visit(level - 1, distance2):
                    unvisited = min(unvisited, distance2)
                    return False
            else:
                coefficients = combine(reduction.transform, suffix)
                if constraints.accepts(coefficients):
                    ambient = combine(reduction.basis.columns, suffix)
                    retain(candidates, Point(distance2, coefficients, ambient), limit)
                    accepted += 1
                    if limit is not None and len(candidates) == limit:
                        bound = candidates[-1].distance
        return True

    complete = visit(len(suffix) - 1, projected.residual)
    return SearchResult(tuple(candidates), Certificate(radius2, bound, projected.residual,
                        budget.visited, accepted, complete, unvisited), reduction)
