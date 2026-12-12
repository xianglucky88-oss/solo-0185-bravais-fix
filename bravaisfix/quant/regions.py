"""Exact rational two-dimensional convex geometry.

A :class:`HalfPlane` is the closed set ``a*x + b*y <= c`` with rational
coefficients.  Polygons are convex and stored counterclockwise.  Every routine
uses :class:`~fractions.Fraction`, so clipped regions and their moments are
lossless.
"""
from dataclasses import dataclass
from fractions import Fraction

Vec = tuple[Fraction, Fraction]


def _q(value):
    if isinstance(value, bool) or not isinstance(value, (int, Fraction)):
        raise TypeError('geometry coordinates must be int or Fraction')
    return Fraction(value)


@dataclass(frozen=True)
class HalfPlane:
    """Closed half-plane ``a*x + b*y <= c`` with a non-zero rational normal."""

    a: Fraction
    b: Fraction
    c: Fraction

    def __post_init__(self):
        a, b, c = _q(self.a), _q(self.b), _q(self.c)
        if a == 0 and b == 0:
            raise ValueError('half-plane normal must be non-zero')
        object.__setattr__(self, 'a', a)
        object.__setattr__(self, 'b', b)
        object.__setattr__(self, 'c', c)

    def value(self, point):
        """Signed functional ``a*x + b*y``."""
        return self.a * point[0] + self.b * point[1]

    def contains(self, point):
        return self.value(point) <= self.c

    @classmethod
    def bisector(cls, center, other, metric):
        """Half-plane closer (under the diagonal metric) to ``center``.

        ``d(x, center)^2 <= d(x, other)^2`` cancels the quadratic terms and
        rearranges to ``a*x + b*y <= c`` with the normal ``a, b`` pointing from
        ``center`` toward ``other``.  For example center=(0,0), other=(2,0)
        under the unit metric yields ``x <= 1``.
        """
        w = metric.weights
        delta = tuple(other[i] - center[i] for i in range(2))
        a = 2 * w[0] * delta[0]
        b = 2 * w[1] * delta[1]
        c = (w[0] * (other[0] ** 2 - center[0] ** 2)
             + w[1] * (other[1] ** 2 - center[1] ** 2))
        return cls(a, b, c)


@dataclass(frozen=True)
class Polygon:
    """A convex polygon with strictly positive area, vertices counterclockwise."""

    vertices: tuple

    def __post_init__(self):
        vertices = tuple((_q(x), _q(y)) for x, y in self.vertices)
        if len(vertices) < 3:
            raise ValueError('a polygon needs at least three vertices')
        area2 = sum(start[0] * end[1] - start[1] * end[0]
                    for start, end in _edges(vertices))
        if area2 <= 0:
            raise ValueError('polygon must be counterclockwise with positive area')
        object.__setattr__(self, 'vertices', vertices)

    @classmethod
    def rectangle(cls, lower, upper):
        x0, y0 = _q(lower[0]), _q(lower[1])
        x1, y1 = _q(upper[0]), _q(upper[1])
        if not (x0 < x1 and y0 < y1):
            raise ValueError('rectangle must have positive width and height')
        return cls(((x0, y0), (x1, y0), (x1, y1), (x0, y1)))

    @property
    def area(self):
        return polygon_area(self)

    def contains(self, point):
        point = (_q(point[0]), _q(point[1]))
        return all(_edge_side(vertices_i, vertices_j, point) >= 0
                   for vertices_i, vertices_j in _edges(self.vertices))

    def edge_planes(self):
        """Closed left-side half-planes of the counterclockwise edges."""
        return [HalfPlane(_edge_a(start, end), _edge_b(start, end),
                          _edge_c(start, end))
                for start, end in _edges(self.vertices)]


def _edge_a(start, end):
    return start[1] - end[1]


def _edge_b(start, end):
    return end[0] - start[0]


def _edge_c(start, end):
    return (start[1] - end[1]) * start[0] + (end[0] - start[0]) * start[1]


def _edges(vertices):
    count = len(vertices)
    return [(vertices[i], vertices[(i + 1) % count]) for i in range(count)]


def _edge_side(start, end, point):
    """Positive on the left of the directed edge start->end (inside CCW)."""
    return ((end[0] - start[0]) * (point[1] - start[1])
            - (end[1] - start[1]) * (point[0] - start[0]))


def _line_intersection(start, end, plane):
    """Parameter t with ``start + t*(end-start)`` on the boundary line."""
    fs = plane.value(start)
    fe = plane.value(end)
    return (plane.c - fs) / (fe - fs)


def clip_polygon(polygon, plane):
    """Clip a convex polygon against a closed half-plane (Sutherland-Hodgman).

    Returns ``None`` when the intersection has no interior (empty or a
    zero-area point/segment contact); use :func:`clip_intersection` when such
    degenerate contacts still matter.
    """
    intersection = clip_intersection(polygon, plane)
    if isinstance(intersection, Polygon):
        return intersection
    return None


@dataclass(frozen=True)
class Segment2:
    """A closed non-degenerate segment used for degenerate cell contacts."""

    start: tuple
    end: tuple

    def __post_init__(self):
        start = (_q(self.start[0]), _q(self.start[1]))
        end = (_q(self.end[0]), _q(self.end[1]))
        if start == end:
            raise ValueError('segment must be non-degenerate')
        object.__setattr__(self, 'start', start)
        object.__setattr__(self, 'end', end)


@dataclass(frozen=True)
class Point2:
    point: tuple

    def __post_init__(self):
        object.__setattr__(self, 'point', (_q(self.point[0]),
                                          _q(self.point[1])))


def clip_intersection(polygon, plane):
    """Intersect a convex polygon with a closed half-plane.

    Returns a :class:`Polygon` (positive area), a :class:`Segment2`, a
    :class:`Point2`, or ``None`` for an empty intersection.
    """
    vertices = polygon.vertices
    output = []
    for start, end in _edges(vertices):
        start_in = plane.contains(start)
        end_in = plane.contains(end)
        if end_in:
            if not start_in:
                t = _line_intersection(start, end, plane)
                output.append(tuple(start[i] + t * (end[i] - start[i])
                                    for i in range(2)))
            output.append(end)
        elif start_in:
            t = _line_intersection(start, end, plane)
            output.append(tuple(start[i] + t * (end[i] - start[i])
                                for i in range(2)))
    unique = []
    for vertex in output:
        if not unique or vertex != unique[-1]:
            unique.append(vertex)
    if len(unique) > 1 and unique[0] == unique[-1]:
        unique.pop()
    if not unique:
        return None
    area = polygon_area_vertices(unique)
    if area > 0:
        return Polygon(tuple(unique))
    if len(unique) >= 2:
        # All surviving points are collinear; keep the two extremes.
        return Segment2(unique[0], unique[-1])
    return Point2(unique[0])


def polygon_area_vertices(vertices):
    return Fraction(1, 2) * sum(xi * yj - yi * xj
                                for (xi, yi), (xj, yj) in _edges(vertices))


def polygon_area(polygon):
    return polygon_area_vertices(polygon.vertices)


def polygon_moments(polygon):
    """Return ``(area, integral x, integral y, integral x^2, integral y^2)``.

    Integrals are over the polygon with unit density, via the standard
    divergence-theorem formulae on counterclockwise vertices.
    """
    area = Fraction()
    int_x = Fraction()
    int_y = Fraction()
    int_x2 = Fraction()
    int_y2 = Fraction()
    for (xi, yi), (xj, yj) in _edges(polygon.vertices):
        cross = xi * yj - yi * xj
        area += cross
        int_x += (xi + xj) * cross
        int_y += (yi + yj) * cross
        int_x2 += (xi * xi + xi * xj + xj * xj) * cross
        int_y2 += (yi * yi + yi * yj + yj * yj) * cross
    return (area / 2, int_x / 6, int_y / 6, int_x2 / 12, int_y2 / 12)


def segment_interval_in_polygon(start, end, polygon):
    """Intersect the open/closed segment with a convex polygon.

    Returns the parameter interval ``(t0, t1)`` with ``0 <= t0 <= t1 <= 1``
    for which ``start + t*(end-start)`` is inside, or ``None`` if empty.
    Boundary points are included.
    """
    lo, hi = Fraction(0), Fraction(1)
    for edge_start, edge_end in _edges(polygon.vertices):
        # Left-of-edge inequality: s(t) = s0 + t*sd >= 0.
        s0 = _edge_side(edge_start, edge_end, start)
        s1 = _edge_side(edge_start, edge_end, end)
        sd = s1 - s0
        if sd == 0:
            if s0 < 0:
                return None
            continue
        root = -s0 / sd
        if sd > 0:  # t >= root
            if root > lo:
                lo = root
        else:       # t <= root
            if root < hi:
                hi = root
        if lo > hi:
            return None
    if lo > hi:
        return None
    return lo, hi
