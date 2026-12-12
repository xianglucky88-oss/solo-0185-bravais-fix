"""relay 应用层离线端到端演示：定位 → 分类 → 交接核对（纯精确有理）。

运行：``python3 -I -m bravaisfix.relay.demo``
"""
from fractions import Fraction as Q
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from bravaisfix import Basis, Metric
from bravaisfix.relay import (
    Classifier,
    EndpointSpec,
    Inbox,
    LocalizationRequest,
    Reading,
    ReportRecord,
    Verdict,
    classify,
    localize,
    reconcile,
)
from bravaisfix.relay.localize import NO_LATTICE_POINT, NO_VALID_REPORT


def build_request():
    # 二维整数格，盒内枚举原格基系数。
    basis = Basis(((2, 0), (1, 3)))
    endpoints = (
        EndpointSpec('station-a', (Q(4), Q(8)), Metric((1, 2))),
        EndpointSpec('station-b', (Q(6), Q(10)), Metric((3, 1))),
    )
    return LocalizationRequest(
        request_id='REQ-1',
        basis=basis,
        box=((-3, 3), (-3, 3)),
        endpoints=endpoints,
        weights=(Q(1, 2), Q(2, 3)),
        reports=(
            Reading('station-a', (Q(1), Q(7))),
            # 整圈等价读数（第二坐标减一个周期 8），误差必须与原值完全一致。
            Reading('station-b', (Q(5) + 6, Q(3) - 10)),
        ),
    )


def run():
    request = build_request()
    report = localize(request)
    assert report.status == 'complete', report
    localization = report.localization
    print(f'请求 {request.request_id}：盒内联合加权最优 {len(localization.candidates)} 个并列候选')
    for candidate in localization.candidates:
        errors = ', '.join(f'{eid}={err}' for eid, err in candidate.endpoint_errors)
        print(f'  身份={candidate.coefficients} 物理坐标={candidate.ambient} '
              f'联合误差={candidate.joint_error} 逐端[{errors}]')

    classifier = Classifier(
        coordinate_coefficients=(Q(1, 2), Q(-1, 3)),
        error_coefficients=(Q(2), Q(1)),
        bias=Q(1, 4),
        threshold=Q(5),
        endpoint_order=localization.endpoint_order,
    )
    classification = classify(report, classifier)
    print(f'分类：{classification.verdict} 分数下界={classification.score_lower} '
          f'上界={classification.score_upper} 门槛={classification.threshold}')
    for identity, score in classification.candidate_scores:
        print(f'  候选 {identity} 分数={score}')

    # 收报层：乱序、换站、重送后汇聚结果与集中处理逐候选一致。
    inbox = Inbox([request])
    for record in (
        ReportRecord('REQ-1', 'station-b', (Q(5), Q(3)), station_id='hub-2', sequence=2),
        ReportRecord('REQ-1', 'station-a', (Q(1), Q(7)), station_id='hub-1', sequence=1),
        ReportRecord('REQ-1', 'station-a', (Q(1), Q(7)), station_id='hub-3', sequence=3),
    ):
        inbox.add(record)
    assert inbox.is_complete('REQ-1')
    rebuilt = LocalizationRequest(
        'REQ-1', request.basis, request.box, request.endpoints, request.weights,
        inbox.readings('REQ-1'))
    assert localize(rebuilt).localization.candidates == localization.candidates
    print('乱序/换站/重送汇聚后定位结果与集中处理完全一致')

    # 干净交接应核对通过。
    clean = reconcile(request, report, classification, classifier)
    assert clean.passed, clean.findings
    print(f'干净交接核对通过：{clean.localization_identities == clean.classification_identities}')

    # 缺报与空盒状态。
    missing = localize(LocalizationRequest(
        'REQ-2', request.basis, request.box, request.endpoints, request.weights,
        (Reading('station-a', (Q(1), Q(7))),)))
    assert missing.status == NO_VALID_REPORT
    empty = localize(LocalizationRequest(
        'REQ-3', request.basis, ((1, 0), (-3, 3)), request.endpoints,
        request.weights, request.reports))
    assert empty.status == NO_LATTICE_POINT
    print(f'状态标记：缺报={missing.status}（缺 {missing.missing_endpoints}），空盒={empty.status}')
    print('Verdict 取值：', '/'.join(Verdict.ALL))


if __name__ == '__main__':
    run()
