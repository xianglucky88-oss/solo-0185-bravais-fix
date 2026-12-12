"""Canonical calibration version fingerprint.

The digest is computed solely from physical quantities: metric weights,
deployment region, physical codeword cells, adjudication order, fixed scores
and threshold, and the calibration statistics.  Integer lattice coordinates are
basis-independent, so an equivalent basis change yields the same version.
"""
from fractions import Fraction


from .regions import Point2, Polygon, Segment2


def _rational(value):
    value = Fraction(value)
    return f'{value.numerator}/{value.denominator}'


def _point(value):
    return '(' + ','.join(_rational(v) for v in value) + ')'


def _polygon(polygon):
    return '[' + ';'.join(_point(vertex) for vertex in polygon.vertices) + ']'


def _cell_geometry(cell):
    geometry = cell.geometry
    if isinstance(geometry, Polygon):
        return 'area' + _polygon(geometry)
    if isinstance(geometry, Segment2):
        return 'seg' + _point(geometry.start) + '->' + _point(geometry.end)
    if isinstance(geometry, Point2):
        return 'pt' + _point(geometry.point)
    raise RuntimeError('unknown cell geometry')


def canonical_digest(cells, order, model, result=None):
    """Return a stable SHA-256 hex digest identifying the loaded calibration."""
    import hashlib

    lines = []
    lines.append('metric=' + ','.join(_rational(w) for w in cells.metric.weights))
    lines.append('region=' + _point(cells.lower) + ':' + _point(cells.upper))
    lines.append('cells=' + '|'.join(
        _point(cell.codeword) + '=' + _cell_geometry(cell)
        for cell in sorted(cells.cells, key=lambda cell: cell.codeword)))
    lines.append('order=' + '>'.join(_point(codeword) for codeword in order))
    lines.append('threshold=' + _rational(model.threshold))
    lines.append('scores=' + '|'.join(
        _point(codeword) + '=' + _rational(model.score(codeword))
        for codeword in sorted(model.scores)))
    if result is not None:
        lines.append('occupancy=' + '|'.join(
            _point(codeword) + '=' + _rational(mass)
            for codeword, mass in sorted(result.occupancy.items())))
        lines.append('tp=' + _rational(result.tp_mass))
        lines.append('fp=' + _rational(result.fp_mass))
        lines.append('tn=' + _rational(result.tn_mass))
        lines.append('fn=' + _rational(result.fn_mass))
        lines.append('ed2=' + _rational(result.expected_dist2))
    payload = '\n'.join(lines)
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()
