"""Pause and resume exact best-first lattice search at node boundaries."""
from heapq import heappop, heappush
from itertools import count

from .center import center
from .certificate import Certificate, SearchResult
from .constraints import Constraints
from .coordinates import combine
from .frontier import closest_first
from .numbers import integer_interval, rational
from .prepare import prepare
from .ranking import Point, retain
from .residue_filter import ResidueRule, progression


def choices(midpoint, norm, partial, bound, allowed):
    residue, step = allowed
    shifted = (midpoint - residue) / step
    interval = integer_interval(shifted, (bound - partial) / (norm * step**2))
    for quotient in closest_first(interval, shifted):
        value = residue + step * quotient
        yield partial + norm * (value - midpoint)**2, value


class BallSearch:
    """Keep one queued candidate per sibling stream, ordered by exact distance bound."""

    def __init__(self, problem, radius2, *, constraints=Constraints(), limit=None, reduction=True):
        radius2 = rational(radius2)
        if radius2 < 0 or (limit is not None and (type(limit) is not int or limit < 1)):
            raise ValueError('invalid radius or result limit')
        constraints.validate(problem.basis.rank)
        self._space = prepare(problem, reduction)
        self._constraints = constraints
        self._rules = tuple(ResidueRule.project(rule, self._space.reduction.transform)
                            for rule in constraints.modular)
        self._limit = limit
        self._initial = self._bound = radius2
        self._heap = []
        self._serial = count()
        self._points = []
        self._visited = self._accepted = 0
        self._branch(problem.basis.rank - 1, (), self._space.projection.residual)

    def _offer(self, level, suffix, siblings):
        following = next(siblings, None)
        if following is not None and following[0] <= self._bound:
            distance, coordinate = following
            heappush(self._heap, (distance, next(self._serial), level, suffix, coordinate, siblings))

    def _branch(self, level, suffix, partial):
        gs, projected = self._space.gs, self._space.projection
        allowed = progression(self._rules, level, suffix)
        if allowed is not None:
            # The existing center routine takes a full vector in basis order.
            midpoint = center(gs, projected, (0,) * (level + 1) + suffix, level)
            siblings = choices(midpoint, gs.norms[level], partial, self._bound, allowed)
            self._offer(level, suffix, siblings)

    def _accept(self, coefficients, distance):
        reduced = self._space.reduction
        original = combine(reduced.transform, coefficients)
        if self._constraints.accepts(original):
            point = Point(distance, original, combine(reduced.basis.columns, coefficients))
            retain(self._points, point, self._limit)
            self._accepted += 1
            if self._limit is not None and len(self._points) == self._limit:
                self._bound = self._points[-1].distance

    def _open_bound(self):
        if self._heap and self._heap[0][0] <= self._bound:
            return self._heap[0][0]
        return None

    @property
    def result(self):
        """Snapshot the candidates and the tight lower bound of the live frontier."""
        open_bound = self._open_bound()
        proof = Certificate(self._initial, self._bound, self._space.projection.residual,
                            self._visited, self._accepted, open_bound is None, open_bound)
        return SearchResult(tuple(self._points), proof, self._space.reduction)

    def advance(self, nodes):
        """Expand up to this many additional nodes, then return a snapshot."""
        if type(nodes) is not int or nodes < 0:
            raise ValueError('node allowance must be a nonnegative integer')
        for _ in range(nodes):
            if self._open_bound() is None:
                self._heap.clear()
                break
            distance, _, level, suffix, coordinate, siblings = heappop(self._heap)
            self._visited += 1
            coefficients = (coordinate,) + suffix
            if level:
                self._branch(level - 1, coefficients, distance)
            else:
                self._accept(coefficients, distance)
            self._offer(level, suffix, siblings)
        report = self.result
        if report.certificate.complete:
            self._heap.clear()
        return report
