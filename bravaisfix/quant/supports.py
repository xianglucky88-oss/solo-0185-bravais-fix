"""Calibration supports: point masses, non-degenerate segments, convex polygons.

Each record carries a true binary label, a positive rational weight and one
support.  The reading is uniform on the point (atom), segment length or polygon
area respectively, and every support lies inside the bounded deployment region.
"""
from dataclasses import dataclass
from fractions import Fraction

from .regions import Polygon, _q


def _positive_weight(weight):
    weight = _q(weight)
    if weight <= 0:
        raise ValueError('record weights must be positive rationals')
    return weight


def _point(value):
    point = (_q(value[0]), _q(value[1]))
    return point


@dataclass(frozen=True)
class PointSupport:
    point: tuple

    def __post_init__(self):
        object.__setattr__(self, 'point', _point(self.point))

    @property
    def kind(self):
        return 'point'


@dataclass(frozen=True)
class SegmentSupport:
    start: tuple
    end: tuple

    def __post_init__(self):
        start, end = _point(self.start), _point(self.end)
        if start == end:
            raise ValueError('segment must be non-degenerate')
        object.__setattr__(self, 'start', start)
        object.__setattr__(self, 'end', end)

    @property
    def kind(self):
        return 'segment'

    def at(self, t):
        return tuple(self.start[i] + t * (self.end[i] - self.start[i])
                     for i in range(2))

    def squared_length(self):
        return sum((self.end[i] - self.start[i]) ** 2 for i in range(2))


@dataclass(frozen=True)
class PolygonSupport:
    polygon: Polygon

    @property
    def kind(self):
        return 'polygon'


@dataclass(frozen=True)
class Record:
    """One calibration record: binary label, positive weight and a support."""

    label: int
    weight: Fraction
    support: object

    def __post_init__(self):
        if self.label not in (0, 1):
            raise ValueError('label must be 0 (negative) or 1 (positive)')
        object.__setattr__(self, 'weight', _positive_weight(self.weight))
        if not isinstance(self.support,
                          (PointSupport, SegmentSupport, PolygonSupport)):
            raise TypeError('unsupported calibration support')
