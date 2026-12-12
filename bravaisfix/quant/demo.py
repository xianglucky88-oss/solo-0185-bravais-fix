"""Deterministic demonstration of the shared two-dimensional quantizer.

Run ``python3 -m bravaisfix.quant.demo`` to build certified Voronoi cells,
calibrate on point/segment/polygon records, choose an adjudication order under
occupancy and false-positive caps, and exercise the device acceptance protocol.
Every number is an exact rational.
"""
from fractions import Fraction as Q

from ..basis import Basis
from ..metric import Metric
from . import (
    DeviceReport, FixedModel, PointSupport, Polygon, PolygonSupport, Record,
    SampleResult, SegmentSupport, accept_device, build_cells, calibrate,
    canonical_digest, choose_order, merge_calibrations, Quantizer,
)


def run():
    basis = Basis(((2, 0), (1, 2)))
    metric = Metric((1, 2))
    lower, upper = (-3, -3), (3, 3)

    cells = build_cells(basis, lower, upper, metric)
    print(f'certified {len(cells.codewords)} nearest codewords; '
          f'cells cover the region: {cells.certificate["covered"]}')

    model = FixedModel(
        {cw: (Q(3, 4) if sum(cw) >= 0 else Q(1, 4))
         for cw in cells.codewords}, Q(1, 2))

    records = (
        Record(1, Q(2), PointSupport((1, 0))),
        Record(0, Q(3), SegmentSupport((-2, -2), (2, 2))),
        Record(1, Q(5), PolygonSupport(
            Polygon.rectangle((Q(-1, 2), Q(-1, 2)),
                              (Q(1, 2), Q(1, 2))))),
        Record(0, Q(1), PointSupport((-2, 1))),
    )

    choice = choose_order(records, cells, model, sorted(cells.codewords),
                          occupancy_caps=Q(9, 10),
                          false_positive_cap=Q(1, 2))
    result = choice.result
    print('order head:', choice.order[:3])
    print('occupancy sums to:', sum(result.occupancy.values()))
    print('TP/FP masses:', result.tp_mass, result.fp_mass)
    print('expected squared reconstruction error:', result.expected_dist2)

    # Re-sharding must leave every statistic unchanged.
    merged = merge_calibrations((
        calibrate(records[:2], cells, model, choice.order),
        calibrate(records[2:], cells, model, choice.order)))
    assert merged.occupancy == result.occupancy
    assert merged.expected_dist2 == result.expected_dist2

    version = canonical_digest(cells, choice.order, model, result)
    quantizer = Quantizer(cells, choice.order, model)
    inputs = [('s1', (1, 0)), ('s2', (-2, 1)),
              ('s3', (Q(1, 2), Q(-1, 2)))]
    samples = []
    for sample_id, point in inputs:
        q = quantizer.quantize(point)
        samples.append(SampleResult(sample_id, q.codeword, q.score, q.label))
    report = DeviceReport('device-A', version, tuple(samples))
    verdict = accept_device(report, inputs, quantizer, version)
    print('acceptance:', verdict.status.value, '-', verdict.detail)
    assert verdict.activatable
    print('QUANT DEMO OK')


if __name__ == '__main__':
    run()
