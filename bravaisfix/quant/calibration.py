"""Exact calibration integrals over point, segment and polygon supports.

For every record the reading is uniform, so a record contributes to a codeword
in proportion to the measure (atom count, Euclidean length, area) of the part
of its support quantized to that codeword.  All moments are evaluated exactly
with :mod:`fractions`, including the expected squared reconstruction error.

Tie loci (point atoms on a bisector, or a segment running along one) are kept
as explicit pieces carrying the full set of equidistant codewords; the
adjudication order decides which physical codeword receives them.  Polygon
edges have zero area and therefore never affect area measures.
"""
from dataclasses import dataclass
from fractions import Fraction

from .cells import normalize_codeword
from .regions import (Point2, clip_polygon, polygon_moments,
                      segment_interval_in_polygon)
from .supports import PointSupport, PolygonSupport, Record, SegmentSupport


@dataclass(frozen=True)
class Piece:
    """One codeword's share of a record's uniform measure.

    ``tie`` holds the full equidistant set when the piece lies on a bisector;
    otherwise it is a singleton equal to ``codeword``.
    """

    record_index: int
    label: int
    codeword: tuple
    tie: frozenset
    measure: Fraction
    norm_measure: Fraction          # measure / support's own total measure
    dist2_integral: Fraction        # integral of squared metric distance
    ed2: Fraction                   # mean squared distance over this piece


def _point_distance(metric, point, codeword):
    residual = tuple(point[i] - codeword[i] for i in range(2))
    return metric.dot(residual, residual)


def _point_piece(index, label, codeword, tie, d2):
    return Piece(index, label, codeword, frozenset(tie),
                 Fraction(1), Fraction(1), d2, d2)


def _degenerate_segment_interval(cell, start, end):
    """Parameter interval where the segment overlaps a degenerate cell."""
    geometry = cell.geometry
    if isinstance(geometry, Point2):
        hits = [t for t in _collinear_parameters(geometry.point, start, end)]
        return (hits[0], hits[0]) if hits else None
    lo = hi = None
    for vertex in (geometry.start, geometry.end):
        for t in _collinear_parameters(vertex, start, end):
            lo = t if lo is None else min(lo, t)
            hi = t if hi is None else max(hi, t)
    if lo is None:
        return None
    return lo, hi


def _collinear_parameters(point, start, end):
    delta = (end[0] - start[0], end[1] - start[1])
    cross = delta[0] * (point[1] - start[1]) - delta[1] * (point[0] - start[0])
    if cross != 0:
        return ()
    if delta[0] != 0:
        t = (point[0] - start[0]) / delta[0]
    else:
        t = (point[1] - start[1]) / delta[1]
    return (t,) if 0 <= t <= 1 else ()


def _segment_pieces(index, label, support, cells):
    """Split a segment by the certified cell polygons using rational cuts.

    Every segment/cell intersection is an interval whose endpoints are rational
    line intersections.  The positive-length intervals must partition [0, 1];
    identical intervals mean the segment runs along a shared bisector and are a
    genuine tie.  Single contact points have zero length and move no measure.
    """
    start, end = support.start, support.end
    grouped = {}
    for cell in cells.cells:
        if cell.polygon is None:
            # Degenerate point/segment contact: contributes zero length unless
            # the support runs along the contact segment.
            interval = _degenerate_segment_interval(cell, start, end)
        else:
            inside = segment_interval_in_polygon(start, end, cell.polygon)
            interval = inside
        if interval is None:
            continue
        lo, hi = interval
        if hi > lo:
            grouped.setdefault((lo, hi), []).append(cell.codeword)

    spans = sorted(grouped)
    if not spans or spans[0][0] != 0 or spans[-1][1] != 1:
        raise RuntimeError('segment coverage certification failed')
    for (_, prev_hi), (next_lo, _) in zip(spans, spans[1:]):
        if prev_hi != next_lo:
            raise RuntimeError('segment leaves a certified cell gap')

    pieces = []
    for lo, hi in spans:
        tie = frozenset(grouped[(lo, hi)])
        winner = min(tie)  # physical resolution is applied later via the order
        pieces.append(_segment_piece(index, label, support, cells,
                                     winner, tie, lo, hi))
    return pieces


def _segment_piece(index, label, support, cells, winner, tie, lo, hi):
    # d2(t) = a*t^2 + b*t + c under the diagonal metric.
    start, end = support.start, support.end
    delta = tuple(end[i] - start[i] for i in range(2))
    metric = cells.metric
    a = sum(metric.weights[i] * delta[i] ** 2 for i in range(2))
    b = sum(2 * metric.weights[i] * (start[i] - winner[i]) * delta[i]
            for i in range(2))
    c = sum(metric.weights[i] * (start[i] - winner[i]) ** 2
            for i in range(2))
    length_fraction = hi - lo
    # Integral over [lo, hi] of a*t^2 + b*t + c dt.
    integral = (a * (hi ** 3 - lo ** 3) / 3
                + b * (hi ** 2 - lo ** 2) / 2
                + c * (hi - lo))
    mean = integral / length_fraction
    return Piece(index, label, winner, frozenset(tie),
                 length_fraction, length_fraction, integral, mean)


def _polygon_pieces(index, label, support, cells):
    pieces = []
    for cell in cells.cells:
        clipped = support.polygon
        # Intersect with the cell polygon directly via its bisector planes.
        from .regions import HalfPlane
        for other in cells.codewords:
            if other == cell.codeword:
                continue
            clipped = clip_polygon(clipped,
                                   HalfPlane.bisector(cell.codeword, other,
                                                      cells.metric))
            if clipped is None:
                break
        if clipped is None:
            continue
        area, int_x, int_y, int_x2, int_y2 = polygon_moments(clipped)
        total_area = support.polygon.area
        cx, cy = cell.codeword
        w = cells.metric.weights
        dist2_integral = (w[0] * (int_x2 - 2 * cx * int_x + cx * cx * area)
                          + w[1] * (int_y2 - 2 * cy * int_y + cy * cy * area))
        pieces.append(Piece(index, label, cell.codeword,
                            frozenset((cell.codeword,)),
                            area, area / total_area,
                            dist2_integral, dist2_integral / area))
    return pieces


@dataclass(frozen=True)
class CalibrationResult:
    """Normalized calibration statistics independent of record sharding."""

    total_weight: Fraction
    record_weights: tuple
    occupancy: dict                       # codeword -> normalized weight
    pieces: tuple
    tp_mass: Fraction                     # positive records judged positive
    fp_mass: Fraction                     # negative records judged positive
    tn_mass: Fraction                     # negative records judged negative
    fn_mass: Fraction                     # positive records judged negative
    positive_weight: Fraction
    negative_weight: Fraction
    expected_dist2: Fraction              # weighted mean squared reconstruction
    tie_pieces: tuple
    order: tuple | None                   # adjudication order used, if applied

    @property
    def true_positive_quality(self):
        return self.tp_mass

    @property
    def false_positive_quality(self):
        return self.fp_mass

    @property
    def codewords(self):
        return frozenset(self.occupancy)


def calibrate(records, cells, model, order=None):
    """Compute exact calibration statistics for a batch of records.

    ``order`` is the deployer's adjudication priority as a sequence of physical
    codewords; tie pieces are assigned to the earliest listed codeword.  When
    omitted, tie pieces are retained unresolved and excluded from the resolved
    occupancy/quality masses (they still count in the order-independent
    reconstruction error).
    """
    records = tuple(records)
    if not records:
        raise ValueError('calibration requires at least one record')
    for record in records:
        if not isinstance(record, Record):
            raise TypeError('calibration expects Record instances')
    if order is not None:
        order = tuple(normalize_codeword(codeword) for codeword in order)
        if set(order) != set(cells.codewords):
            raise ValueError('adjudication order must permute every codeword')
        priority = {codeword: rank for rank, codeword in enumerate(order)}

    total_weight = sum((record.weight for record in records), Fraction())
    occupancy = {codeword: Fraction() for codeword in cells.codewords}
    tp = fp = tn = fn = Fraction()
    positive_weight = negative_weight = Fraction()
    dist2_weighted = Fraction()
    all_pieces = []
    tie_pieces = []

    for index, record in enumerate(records):
        support = record.support
        share = record.weight / total_weight
        if record.label == 1:
            positive_weight += record.weight / total_weight
        else:
            negative_weight += record.weight / total_weight

        if isinstance(support, PointSupport):
            nearest = cells.nearest_set(support.point)
            if len(nearest) == 1:
                codeword = next(iter(nearest))
                pieces = [_point_piece(index, record.label, codeword,
                                       nearest,
                                       _point_distance(cells.metric,
                                                       support.point, codeword))]
            else:
                if order is None:
                    piece = Piece(index, record.label, None, nearest,
                                  Fraction(1), Fraction(1),
                                  min(_point_distance(cells.metric,
                                                      support.point, cw)
                                      for cw in nearest),
                                  min(_point_distance(cells.metric,
                                                      support.point, cw)
                                      for cw in nearest))
                    pieces = [piece]
                    tie_pieces.append(piece)
                else:
                    codeword = min(nearest, key=lambda cw: priority[cw])
                    pieces = [_point_piece(index, record.label, codeword,
                                           nearest,
                                           _point_distance(cells.metric,
                                                           support.point,
                                                           codeword))]
        elif isinstance(support, SegmentSupport):
            raw = _segment_pieces(index, record.label, support, cells)
            pieces = []
            for piece in raw:
                if len(piece.tie) > 1:
                    if order is None:
                        unresolved = Piece(index, record.label, None, piece.tie,
                                           piece.measure, piece.norm_measure,
                                           piece.dist2_integral, piece.ed2)
                        pieces.append(unresolved)
                        tie_pieces.append(unresolved)
                        continue
                    winner = min(piece.tie, key=lambda cw: priority[cw])
                    piece = Piece(index, record.label, winner, piece.tie,
                                  piece.measure, piece.norm_measure,
                                  piece.dist2_integral, piece.ed2)
                pieces.append(piece)
        elif isinstance(support, PolygonSupport):
            pieces = _polygon_pieces(index, record.label, support, cells)
        else:  # pragma: no cover - guarded by Record validation
            raise TypeError('unsupported support')

        all_pieces.extend(pieces)
        for piece in pieces:
            mass = share * piece.norm_measure
            dist2_weighted += mass * piece.ed2
            if piece.codeword is None:
                continue
            occupancy[piece.codeword] += mass
            predicted = model.predict(piece.codeword)
            if predicted == 1 and record.label == 1:
                tp += mass
            elif predicted == 1 and record.label == 0:
                fp += mass
            elif predicted == 0 and record.label == 0:
                tn += mass
            else:
                fn += mass

    return CalibrationResult(
        total_weight=total_weight,
        record_weights=tuple(record.weight for record in records),
        occupancy=occupancy,
        pieces=tuple(all_pieces),
        tp_mass=tp,
        fp_mass=fp,
        tn_mass=tn,
        fn_mass=fn,
        positive_weight=positive_weight,
        negative_weight=negative_weight,
        expected_dist2=dist2_weighted,
        tie_pieces=tuple(tie_pieces),
        order=tuple(order) if order is not None else None,
    )


def merge_calibrations(results):
    """Merge calibration batches exactly as one joint batch would produce.

    Every input must have been resolved with the same order.  Normalized
    weights are recomputed from each batch's record weights, proving that
    re-sharding calibration records cannot change the final statistics.
    """
    results = tuple(results)
    if not results:
        raise ValueError('need at least one calibration result to merge')
    orders = {result.order for result in results}
    if len(orders) != 1:
        raise ValueError('all merged calibrations must share one order')
    order = next(iter(orders))

    grand_weight = sum((result.total_weight for result in results), Fraction())
    occupancy = {}
    tp = fp = tn = fn = Fraction()
    pos_w = neg_w = Fraction()
    dist2 = Fraction()
    pieces = []
    tie_pieces = []
    for result in results:
        scale = result.total_weight / grand_weight
        for codeword, mass in result.occupancy.items():
            occupancy[codeword] = occupancy.get(codeword, Fraction()) + mass * scale
        tp += result.tp_mass * scale
        fp += result.fp_mass * scale
        tn += result.tn_mass * scale
        fn += result.fn_mass * scale
        pos_w += result.positive_weight * scale
        neg_w += result.negative_weight * scale
        dist2 += result.expected_dist2 * scale
        pieces.extend(result.pieces)
        tie_pieces.extend(result.tie_pieces)

    codewords = set()
    for result in results:
        codewords.update(result.occupancy)
    for codeword in codewords:
        occupancy.setdefault(codeword, Fraction())

    return CalibrationResult(
        total_weight=grand_weight,
        record_weights=tuple(w for result in results
                             for w in result.record_weights),
        occupancy=occupancy,
        pieces=tuple(pieces),
        tp_mass=tp,
        fp_mass=fp,
        tn_mass=tn,
        fn_mass=fn,
        positive_weight=pos_w,
        negative_weight=neg_w,
        expected_dist2=dist2,
        tie_pieces=tuple(tie_pieces),
        order=order,
    )
