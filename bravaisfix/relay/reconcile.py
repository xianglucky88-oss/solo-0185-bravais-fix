"""定位报告与分类交接的独立核对（值班员视角）。

对同一条已收齐请求，核对端不相信任何一方的声明，而是从原始采集回报出发
独立复算集中处理应得的结果，再分别比对：

1. 定位报告：候选物理格点身份集合必须与最优集合完全一致——遗漏并列候选、
   额外加入候选、逐端折返误差或联合加权误差不符，均计为定位报告有误；
2. 分类交接：声称使用的候选身份必须恰好来自定位端实际交付的候选，分数
   上下界与批判类按声明模型独立复算；使用未交付候选、套用别条请求结果、
   界或类别不符，均计为分类交接有误。

候选顺序允许不同，一律按身份（原格基整数系数）比较。任一方有误即整体
核对不通过，即使类别碰巧相同也不得放行。
"""
from dataclasses import dataclass, field

from .classify import Classifier, Classification, Verdict, score_candidate
from .localize import (
    COMPLETE,
    Localization,
    LocalizationReport,
    LocalizationRequest,
    localize,
)
from .wraparound import EndpointSpec

LOCALIZATION_FAULT = 'localization'
CLASSIFICATION_FAULT = 'classification'


@dataclass(frozen=True)
class Finding:
    source: str
    code: str
    detail: str


@dataclass(frozen=True)
class Reconciliation:
    request_id: str
    findings: tuple
    expected_identities: tuple
    localization_identities: tuple
    classification_identities: tuple

    @property
    def localization_ok(self):
        return not any(f.source == LOCALIZATION_FAULT for f in self.findings)

    @property
    def classification_ok(self):
        return not any(f.source == CLASSIFICATION_FAULT for f in self.findings)

    @property
    def passed(self):
        return not self.findings


def _check_localization(request, report):
    """独立复算盒内最优集，核对定位报告的身份、逐端误差与联合误差。"""
    findings = []
    if not isinstance(report, LocalizationReport):
        return [Finding(LOCALIZATION_FAULT, 'wrong_report_type',
                        'not a LocalizationReport')], frozenset(), frozenset()
    if report.request_id != request.request_id:
        findings.append(Finding(
            LOCALIZATION_FAULT, 'request_mismatch',
            f'report carries request {report.request_id!r}, expected {request.request_id!r}'))
    expected_report = localize(request)
    if expected_report.status != COMPLETE:
        findings.append(Finding(LOCALIZATION_FAULT, 'not_complete',
                                f'reference localization status is {expected_report.status}'))
        return findings, frozenset(), frozenset()
    expected = expected_report.localization
    if report.status != COMPLETE or report.localization is None:
        findings.append(Finding(LOCALIZATION_FAULT, 'incomplete_handoff',
                                f'localization status {report.status} is not complete'))
        return findings, frozenset(c.identity for c in expected.candidates), frozenset()

    actual = report.localization
    if actual.endpoint_order != expected.endpoint_order:
        findings.append(Finding(
            LOCALIZATION_FAULT, 'roster_mismatch',
            f'endpoint order {actual.endpoint_order} != {expected.endpoint_order}'))

    expected_map = expected.by_identity()
    actual_map = actual.by_identity()
    expected_ids = set(expected_map)
    actual_ids = set(actual_map)
    for identity in sorted(expected_ids - actual_ids):
        findings.append(Finding(
            LOCALIZATION_FAULT, 'missing_tied_candidate',
            f'tied optimum {identity} omitted from localization report'))
    for identity in sorted(actual_ids - expected_ids):
        findings.append(Finding(
            LOCALIZATION_FAULT, 'extra_candidate',
            f'candidate {identity} is not a joint minimizer inside the box'))

    weight_by_id = dict(zip((s.endpoint_id for s in request.endpoints),
                            request.weights, strict=True))
    for identity in sorted(expected_ids & actual_ids):
        expected_candidate = expected_map[identity]
        actual_candidate = actual_map[identity]
        if actual_candidate.ambient != expected_candidate.ambient:
            findings.append(Finding(
                LOCALIZATION_FAULT, 'ambient_mismatch',
                f'candidate {identity} ambient {actual_candidate.ambient} '
                f'!= recomputed {expected_candidate.ambient}'))
        expected_errors = dict(expected_candidate.endpoint_errors)
        actual_errors = dict(actual_candidate.endpoint_errors)
        if set(actual_errors) != set(expected_errors):
            findings.append(Finding(
                LOCALIZATION_FAULT, 'endpoint_error_roster',
                f'candidate {identity} endpoint error keys do not match roster'))
        for endpoint_id, error in expected_errors.items():
            if actual_errors.get(endpoint_id) != error:
                findings.append(Finding(
                    LOCALIZATION_FAULT, 'endpoint_error_mismatch',
                    f'candidate {identity} endpoint {endpoint_id} error '
                    f'{actual_errors.get(endpoint_id)} != recomputed {error}'))
        if actual_candidate.joint_error != expected_candidate.joint_error:
            findings.append(Finding(
                LOCALIZATION_FAULT, 'joint_error_mismatch',
                f'candidate {identity} joint error {actual_candidate.joint_error} '
                f'!= recomputed {expected_candidate.joint_error}'))
        else:
            # 交叉核验联合误差确为权重与逐端误差的加权和。
            weighted_sum = sum(weight_by_id[eid] * err
                               for eid, err in expected_errors.items())
            if weighted_sum != expected_candidate.joint_error:
                findings.append(Finding(
                    LOCALIZATION_FAULT, 'joint_weighting',
                    f'candidate {identity} joint error is not the weighted endpoint sum'))
    if actual.joint_error != expected.joint_error:
        findings.append(Finding(
            LOCALIZATION_FAULT, 'optimum_value_mismatch',
            f'reported optimum {actual.joint_error} != recomputed {expected.joint_error}'))
    return findings, frozenset(expected_ids), frozenset(actual_ids)


def verify_localization(request, report):
    """仅核对定位报告，返回 ``(passed, findings)``。"""
    findings, _, _ = _check_localization(request, report)
    return not findings, tuple(findings)


def _check_classification(request, localization_report, handoff, classifier,
                          expected_ids):
    """以定位端实际交付的候选为准，独立复算分类交接。"""
    findings = []
    if not isinstance(handoff, Classification):
        return [Finding(CLASSIFICATION_FAULT, 'wrong_report_type',
                        'not a Classification')], frozenset()
    if handoff.request_id != request.request_id:
        findings.append(Finding(
            CLASSIFICATION_FAULT, 'request_mismatch',
            f'classification carries request {handoff.request_id!r}, '
            f'expected {request.request_id!r} (possible reuse of another request)'))
    if not isinstance(classifier, Classifier):
        return [Finding(CLASSIFICATION_FAULT, 'model_missing',
                        'declared classifier model required')], frozenset()

    if (localization_report.status != COMPLETE or
            localization_report.localization is None or
            localization_report.localization.status != COMPLETE):
        findings.append(Finding(
            CLASSIFICATION_FAULT, 'classified_without_localization',
            'classification handed off while localization is not complete'))
        return findings, frozenset(handoff.used_identities)

    delivered = localization_report.localization
    delivered_map = delivered.by_identity()
    delivered_ids = set(delivered_map)
    used_ids = set(handoff.used_identities)
    # 身份使用合规性只对照定位端实际交付集；交付集本身是否正确由定位核对负责。
    # 使用未交付身份永远是分类端错误；遗漏只对真实最优候选追责，定位端私自
    # 加入的污染候选未被分类端采用时不构成分类端错误。
    for identity in sorted(used_ids - delivered_ids):
        findings.append(Finding(
            CLASSIFICATION_FAULT, 'undelivered_candidate',
            f'classification uses candidate {identity} not delivered by localization'))
    for identity in sorted((delivered_ids & expected_ids) - used_ids):
        findings.append(Finding(
            CLASSIFICATION_FAULT, 'missing_candidate',
            f'classification omits delivered optimum candidate {identity}'))

    # 用定位端实际交付的候选与逐端误差、声明模型，对分类端声称使用的身份复算。
    recomputed = {}
    for identity in sorted(delivered_ids & used_ids):
        try:
            recomputed[identity] = score_candidate(delivered_map[identity], classifier)
        except (ValueError, TypeError) as exc:
            findings.append(Finding(CLASSIFICATION_FAULT, 'model_misdeclared', str(exc)))
            return findings, used_ids
    claimed = dict(handoff.candidate_scores)
    for identity, score in recomputed.items():
        if identity not in claimed:
            findings.append(Finding(
                CLASSIFICATION_FAULT, 'missing_score',
                f'no score claimed for candidate {identity}'))
        elif claimed[identity] != score:
            findings.append(Finding(
                CLASSIFICATION_FAULT, 'score_mismatch',
                f'candidate {identity} claimed score {claimed[identity]} '
                f'!= recomputed {score}'))

    if recomputed:
        lower = min(recomputed.values())
        upper = max(recomputed.values())
        if handoff.score_lower != lower:
            findings.append(Finding(
                CLASSIFICATION_FAULT, 'lower_bound_mismatch',
                f'claimed lower bound {handoff.score_lower} != recomputed {lower}'))
        if handoff.score_upper != upper:
            findings.append(Finding(
                CLASSIFICATION_FAULT, 'upper_bound_mismatch',
                f'claimed upper bound {handoff.score_upper} != recomputed {upper}'))
        expected_verdict = (Verdict.POSITIVE if lower >= classifier.threshold
                            else Verdict.NEGATIVE if upper < classifier.threshold
                            else Verdict.AMBIGUOUS)
        if handoff.verdict != expected_verdict:
            findings.append(Finding(
                CLASSIFICATION_FAULT, 'verdict_mismatch',
                f'claimed verdict {handoff.verdict} != recomputed {expected_verdict}'))
        if handoff.threshold != classifier.threshold:
            findings.append(Finding(
                CLASSIFICATION_FAULT, 'threshold_mismatch',
                f'claimed threshold {handoff.threshold} != declared {classifier.threshold}'))
    return findings, used_ids


def reconcile(request, localization_report, classification_handoff, classifier):
    """对一条已收齐请求执行完整双向核对，返回 :class:`Reconciliation`。"""
    if not isinstance(request, LocalizationRequest):
        raise TypeError('expected a LocalizationRequest')
    loc_findings, expected_ids, loc_ids = _check_localization(request, localization_report)
    cls_findings, cls_ids = _check_classification(
        request, localization_report, classification_handoff, classifier, expected_ids)
    return Reconciliation(
        request.request_id,
        tuple(loc_findings) + tuple(cls_findings),
        tuple(sorted(expected_ids)),
        tuple(sorted(loc_ids)),
        tuple(sorted(cls_ids)))
