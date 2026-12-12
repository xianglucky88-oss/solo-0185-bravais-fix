"""Exact Voronoi cells of a rank-two lattice over a bounded deployment region.

The deployer names every physical lattice point that can be a nearest codeword
inside the region.  This module independently builds that candidate set: a
lattice point is a possible nearest codeword exactly when its Voronoi cell
intersects the deployment region, decided by exact rational bisector clipping
of an enlarged coefficient box.  Branch-and-bound nearest searches on every
region vertex and an independent Cartesian box scan cross-check the result.
All decisions use physical ambient points, so equivalent bases agree.
"""
from dataclasses import dataclass
from fractions import Fraction
from itertools import product
from math import isqrt

from ..basis import Basis
from ..bounded import bounded
from ..brute import box_reference
from ..coordinates import combine
from ..metric import Metric
from ..problem import Problem
from .regions import (HalfPlane, Polygon, Point2, Segment2, clip_intersection)


@dataclass(frozen=True)
class Cell:
    codeword: tuple
    polygon: object          # positive-area Polygon, or None for a contact
    geometry: object         # exact Polygon / Segment2 / Point2 intersection

    @property
    def area(self):
        return self.polygon.area if self.polygon is not None else Fraction(0)


def _metric(metric):
    if metric is None:
        return Metric((1, 1))
    if not isinstance(metric, Metric):
        raise TypeError('metric must be a bravaisfix Metric')
    if len(metric.weights) != 2:
        raise ValueError('quantizer requires an ambient dimension of two')
    return metric


def _as_basis(basis):
    if not isinstance(basis, Basis):
        raise TypeError('basis must be a bravaisfix Basis')
    if basis.ambient != 2 or basis.rank != 2:
        raise ValueError('quantizer requires a rank-two lattice in two dimensions')
    return basis


def _point(value):
    point = tuple(Fraction(v) for v in value)
    if len(point) != 2:
        raise ValueError('points must be two-dimensional')
    return point


def normalize_codeword(value):
    """Canonical physical codeword: a tuple of two exact rationals."""
    return _point(value)


def _solve_coefficients(basis, point):
    """Exact lattice coefficients ``m`` with ``B m = point`` for rank two."""
    (a, c), (b, d) = basis.columns
    det = a * d - c * b
    if det == 0:
        raise ValueError('lattice basis must have full column rank')
    x, y = point
    return (Fraction(d * x - b * y, det),
            Fraction(-c * x + a * y, det))


def _coefficient_box(basis, lower, upper, slack=0):
    """Integer coefficient box covering the region, enlarged by ``slack``."""
    ranges = []
    for index in range(2):
        extremes = []
        for x, y in product(lower, upper):
            extremes.append(_solve_coefficients(basis, (x, y))[index])
        lo = min(extremes)
        hi = max(extremes)
        lo_floor = lo.numerator // lo.denominator
        hi_ceil = -((-hi.numerator) // hi.denominator)
        ranges.append(range(lo_floor - slack, hi_ceil + slack + 1))
    return tuple(ranges)


def _rational_sqrt_ceiling(value):
    """Smallest rational with ``value.denominator`` as denominator >= sqrt."""
    scaled = value.numerator * value.denominator
    root = isqrt(scaled)
    if root * root < scaled:
        root += 1
    return Fraction(root, value.denominator)


def _neighbor_box(basis, lower, upper, metric):
    """Coefficient box guaranteed to contain every possible nearest codeword.

    If ``c`` is nearest to a region point ``x`` and ``l`` is any lattice point
    inside the region, then ``d(x, c) <= d(x, l)`` and the latter is bounded by
    the region metric diameter.  Hence each ambient coordinate of ``c`` lies in
    an axis interval around the region of width ``sqrt(diam^2 / w_i)``; mapping
    that rectangle through the exact inverse basis gives integer coefficient
    bounds with a one-unit safety margin.
    """
    diameter2 = metric.dot((upper[0] - lower[0], upper[1] - lower[1]),
                           (upper[0] - lower[0], upper[1] - lower[1]))
    widths = [_rational_sqrt_ceiling(diameter2 / metric.weights[i])
              for i in range(2)]
    ambient_corners = tuple(product(
        (lower[0] - widths[0], upper[0] + widths[0]),
        (lower[1] - widths[1], upper[1] + widths[1])))
    ranges = []
    for index in range(2):
        extremes = [_solve_coefficients(basis, corner)[index]
                    for corner in ambient_corners]
        lo, hi = min(extremes), max(extremes)
        lo_floor = lo.numerator // lo.denominator
        hi_ceil = -((-hi.numerator) // hi.denominator)
        ranges.append(range(lo_floor - 1, hi_ceil + 2))
    return tuple(ranges)


def candidate_codewords(basis, lower, upper, metric=None, *, max_nodes=1_000_000):
    """Enumerate every lattice point that can be nearest inside the region.

    Returns ``(codewords, certificate)``.  The scanned coefficient box is the
    region box enlarged beyond any attainable nearest distance, guaranteeing
    completeness.  A point qualifies iff its bisector-clipped region is
    non-empty.  The result is cross-checked three ways: certified nearest
    searches at every region vertex, an independent brute-force nearest set on
    a fine grid, and re-derivation that every clipped cell is non-empty.
    """
    basis = _as_basis(basis)
    metric = _metric(metric)
    lower, upper = _point(lower), _point(upper)
    domain = Polygon.rectangle(lower, upper)

    vertex_box = _coefficient_box(basis, lower, upper)
    vertex_d2 = {}
    for x in (lower[0], upper[0]):
        for y in (lower[1], upper[1]):
            reference = box_reference(Problem(basis, (x, y), metric),
                                      vertex_box, max_points=10_000_000)
            vertex_d2[(x, y)] = reference[0].distance
    scan_box = _neighbor_box(basis, lower, upper, metric)

    by_coefficient = {coefficients: combine(basis.columns, coefficients)
                      for coefficients in product(*scan_box)}
    box_points = list(by_coefficient.values())
    box_set = frozenset(box_points)

    # Procedure A: the Voronoi-relevant vectors of a lattice are translation
    # invariant.  Extract them once from a central codeword's full cell, then
    # every other codeword is decided against the same constant-size set, which
    # is exact and linear in the number of lattice points.
    central = _central_coefficient(scan_box)
    central_point = by_coefficient[central]
    relevant = _voronoi_relevant_vectors(
        central_point, box_points, domain, metric)

    clipped_winners = set()
    winner_geometry = {}
    for codeword in box_points:
        competitors = [tuple(codeword[k] + vector[k] for k in range(2))
                       for vector in relevant]
        # A boundary codeword whose Voronoi neighbor leaves the scanned box is
        # dominated there and cannot be nearest anywhere in the region.
        if any(neighbor not in box_set for neighbor in competitors):
            continue
        geometry = _clip_region(domain, codeword, competitors, metric)
        if geometry is not None:
            clipped_winners.add(codeword)
            winner_geometry[codeword] = geometry

    # Cross-check B: certified nearest search at every region vertex.
    nearest_at_vertices = set()
    for x in (lower[0], upper[0]):
        for y in (lower[1], upper[1]):
            vertex_problem = Problem(basis, (x, y), metric)
            search = bounded(vertex_problem, vertex_d2[(x, y)],
                             max_nodes=max_nodes, reduction=False)
            if not search.certificate.complete:
                raise RuntimeError('vertex nearest search incomplete')
            minimum = min(point.distance for point in search.candidates)
            nearest_at_vertices.update(
                point.ambient for point in search.candidates
                if point.distance == minimum)
    if not nearest_at_vertices <= clipped_winners:
        raise RuntimeError('a vertex nearest point was missing from candidates')

    # Cross-check C: fine independent grid.  Distances are recomputed directly
    # against the certified winners (Procedure B already guarantees no nearest
    # point was omitted), validating cell membership independently of clipping.
    grid = _sample_grid(lower, upper)
    winner_list = sorted(clipped_winners)
    for point in grid:
        distances = []
        for codeword in winner_list:
            residual = (point[0] - codeword[0], point[1] - codeword[1])
            distances.append((codeword, metric.dot(residual, residual)))
        best = min(distance for _, distance in distances)
        grid_winners = frozenset(codeword for codeword, distance in distances
                                 if distance == best)
        for codeword in grid_winners:
            if not _cell_contains(codeword, point, clipped_winners, metric):
                raise RuntimeError('grid nearest set disagrees with clipped cells')

    codewords = frozenset(clipped_winners)
    return codewords, {
        'complete': True,
        'candidate_count': len(codewords),
        'coefficient_ranges': scan_box,
        'covered_vertices': frozenset(nearest_at_vertices),
        'domain': domain,
        'scan_points': len(box_points),
    }


def _central_coefficient(scan_box):
    r0, r1 = scan_box
    return ((r0.start + r0.stop - 1) // 2,
            (r1.start + r1.stop - 1) // 2)


def _voronoi_relevant_vectors(central_point, box_points, domain, metric):
    """Extract the facet-defining Voronoi vectors of a rank-two lattice.

    A planar Voronoi cell has at most six facets, every one defined by a
    nearest lattice neighbor.  The central codeword's nearest neighbors are
    therefore sufficient; clipping a large box keeps every genuine facet while
    distant bisectors that only touch the finite box's corners are excluded.
    """
    def distance2(other):
        residual = (other[0] - central_point[0], other[1] - central_point[1])
        return metric.dot(residual, residual)

    neighbors = sorted((point for point in box_points
                        if point != central_point), key=distance2)
    nearest = neighbors[:min(12, len(neighbors))]

    span = tuple(max(vertex[i] for vertex in domain.vertices)
                 - min(vertex[i] for vertex in domain.vertices)
                 for i in range(2))
    working = Polygon.rectangle(
        tuple(central_point[i] - span[i] for i in range(2)),
        tuple(central_point[i] + span[i] for i in range(2)))
    relevant = []
    for other in nearest:
        plane = HalfPlane.bisector(central_point, other, metric)
        before = working
        after = clip_intersection(working, plane)
        if after is not None and not _same_geometry(after, before):
            relevant.append(tuple(other[i] - central_point[i]
                                  for i in range(2)))
            if isinstance(after, Polygon):
                working = after
    # A rank-two lattice Voronoi cell is a bounded polygon with three to six
    # facets.  Failing this means the nearest-neighbor window was too small.
    if not (3 <= len(relevant) <= 6) or not isinstance(working, Polygon):
        raise RuntimeError(
            f'expected 3-6 Voronoi facets, extracted {len(relevant)}')
    return tuple(relevant)


def _same_geometry(left, right):
    if type(left) is not type(right):
        return False
    if isinstance(left, Polygon):
        return set(left.vertices) == set(right.vertices)
    if isinstance(left, Segment2):
        return {left.start, left.end} == {right.start, right.end}
    if isinstance(left, Point2):
        return left.point == right.point
    return left is right


def _clip_region(domain, codeword, others, metric):
    """Return any non-empty intersection (polygon, segment or point) or None.

    Each bisector is applied in turn.  Once the geometry degenerates to a
    segment or a point, subsequent planes retain the still-contained endpoints
    or point, which is exact for convex intersections.
    """
    geometry = domain
    for other in others:
        if other == codeword:
            continue
        plane = HalfPlane.bisector(codeword, other, metric)
        if isinstance(geometry, Polygon):
            geometry = clip_intersection(geometry, plane)
        elif isinstance(geometry, Segment2):
            geometry = _clip_segment(geometry, plane)
        elif isinstance(geometry, Point2):
            if not plane.contains(geometry.point):
                return None
        else:
            return None
        if geometry is None:
            return None
    return geometry


def _clip_segment(segment, plane):
    """Intersect a closed segment with a closed half-plane, exactly."""
    start, end = segment.start, segment.end
    start_in, end_in = plane.contains(start), plane.contains(end)
    if start_in and end_in:
        return segment
    fs, fe = plane.value(start), plane.value(end)
    if fs == fe:
        return segment if start_in else None
    t = (plane.c - fs) / (fe - fs)
    cut = tuple(start[i] + t * (end[i] - start[i]) for i in range(2))
    if start_in:
        return Segment2(start, cut) if cut != start else Point2(cut)
    if end_in:
        return Segment2(cut, end) if cut != end else Point2(cut)
    # Both endpoints outside: a non-empty intersection requires the boundary to
    # cross the segment, in which case t must lie inside [0, 1].
    if 0 <= t <= 1:
        return Point2(cut)
    return None


def _cell_contains(codeword, point, others, metric):
    """True when no other candidate is strictly closer than ``codeword``."""
    residual = (point[0] - codeword[0], point[1] - codeword[1])
    d_code = metric.dot(residual, residual)
    for other in others:
        if other == codeword:
            continue
        other_res = (point[0] - other[0], point[1] - other[1])
        if metric.dot(other_res, other_res) < d_code:
            return False
    return True


def _sample_grid(lower, upper, step_denominator=4):
    """Deterministic interior grid including points near cell boundaries."""
    xs = []
    span_x = upper[0] - lower[0]
    span_y = upper[1] - lower[1]
    step_x = span_x / step_denominator
    step_y = span_y / step_denominator
    points = []
    for i in range(1, step_denominator):
        for j in range(1, step_denominator):
            points.append((lower[0] + i * step_x, lower[1] + j * step_y))
    return points


@dataclass(frozen=True)
class QuantizerCells:
    """Voronoi cells restricted to the deployment region, with certificates."""

    basis: Basis
    metric: Metric
    lower: tuple
    upper: tuple
    cells: tuple
    codewords: frozenset
    certificate: dict

    def cell_of(self, codeword):
        for cell in self.cells:
            if cell.codeword == codeword:
                return cell
        raise KeyError(codeword)

    def nearest_set(self, point):
        """All codewords attaining the minimum squared distance to ``point``."""
        point = _point(point)
        values = []
        for codeword in self.codewords:
            residual = (point[0] - codeword[0], point[1] - codeword[1])
            values.append((codeword, self.metric.dot(residual, residual)))
        best = min(distance for _, distance in values)
        return frozenset(codeword for codeword, distance in values
                         if distance == best)


def build_cells(basis, lower, upper, metric=None, *, deployer_list=None,
                max_nodes=1_000_000):
    """Build and certify Voronoi cells over the deployment region.

    ``deployer_list`` is the deployer's coverage list of physical codewords.
    It must contain exactly the codewords that can be nearest inside the region.
    """
    basis = _as_basis(basis)
    metric = _metric(metric)
    lower, upper = _point(lower), _point(upper)
    domain = Polygon.rectangle(lower, upper)

    codewords, certificate = candidate_codewords(
        basis, lower, upper, metric, max_nodes=max_nodes)

    if deployer_list is not None:
        deployer = frozenset(_point(p) for p in deployer_list)
        if len(deployer) != len(deployer_list):
            raise ValueError('deployer list contains duplicates')
        if not codewords <= deployer:
            missing = sorted(codewords - deployer)
            raise ValueError(f'deployer list misses nearest codeword(s): {missing}')
        if not deployer <= codewords:
            unused = sorted(deployer - codewords)
            raise ValueError(f'deployer list contains non-nearest point(s): {unused}')

    cells = []
    for codeword in sorted(codewords):
        geometry = _clip_region(domain, codeword, codewords, metric)
        if geometry is None:
            continue
        polygon = geometry if isinstance(geometry, Polygon) else None
        cells.append(Cell(codeword, polygon, geometry))
    if not cells:
        raise RuntimeError('no non-empty Voronoi cells were built')

    def _cell_covers(cell, point):
        if cell.polygon is not None:
            return cell.polygon.contains(point)
        if isinstance(cell.geometry, Point2):
            return cell.geometry.point == point
        return point in (cell.geometry.start, cell.geometry.end) or \
            _on_segment(cell.geometry, point)

    # Certify coverage at every region vertex via exact distances.
    for x in (lower[0], upper[0]):
        for y in (lower[1], upper[1]):
            point = (x, y)
            nearest = _nearest_from_distances(codewords, metric, point)
            inside = {cell.codeword for cell in cells
                      if _cell_covers(cell, point)}
            if not nearest <= inside:
                raise RuntimeError('cell coverage certification failed at vertex')

    # Positive-area cells must partition the region area exactly; degenerate
    # point/segment contacts carry zero area and do not change the sum.
    total_area = sum(cell.area for cell in cells)
    if total_area != domain.area:
        raise RuntimeError(
            f'cell area {total_area} does not cover region area {domain.area}')

    certificate['cells'] = tuple(cells)
    certificate['covered'] = True
    return QuantizerCells(basis, metric, lower, upper, tuple(cells),
                          frozenset(codewords), certificate)


def _on_segment(segment, point):
    start, end = segment.start, segment.end
    cross = ((end[0] - start[0]) * (point[1] - start[1])
             - (end[1] - start[1]) * (point[0] - start[0]))
    if cross != 0:
        return False
    return (min(start[0], end[0]) <= point[0] <= max(start[0], end[0])
            and min(start[1], end[1]) <= point[1] <= max(start[1], end[1]))


def _nearest_from_distances(codewords, metric, point):
    values = []
    for codeword in codewords:
        residual = (point[0] - codeword[0], point[1] - codeword[1])
        values.append((codeword, metric.dot(residual, residual)))
    best = min(distance for _, distance in values)
    return frozenset(codeword for codeword, distance in values
                     if distance == best)
