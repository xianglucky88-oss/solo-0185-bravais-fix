"""relay 应用层端到端测试：纯标准库，python3 -I tests/relay_test.py 运行。"""
import sys
import unittest
from fractions import Fraction as Q
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bravaisfix import Basis, Metric  # noqa: E402
from bravaisfix.relay import (  # noqa: E402
    Candidate,
    Classifier,
    EndpointSpec,
    Inbox,
    Localization,
    LocalizationReport,
    LocalizationRequest,
    Reading,
    ReportRecord,
    Verdict,
    classify,
    dedupe_reports,
    folded_coordinate,
    localize,
    reconcile,
    verify_localization,
)
from bravaisfix.relay.localize import (  # noqa: E402
    NO_LATTICE_POINT,
    NO_VALID_REPORT,
)


def spec(endpoint_id, periods, weights):
    return EndpointSpec(endpoint_id, tuple(map(Q, periods)), Metric(tuple(weights)))


class WraparoundTest(unittest.TestCase):
    def test_folded_coordinate(self):
        self.assertEqual(folded_coordinate(Q(0), Q(4)), 0)
        self.assertEqual(folded_coordinate(Q(3), Q(4)), Q(-1))
        self.assertEqual(folded_coordinate(Q(5), Q(4)), Q(1))
        # 半周期取正代表，结果唯一且与符号方向无关。
        self.assertEqual(folded_coordinate(Q(2), Q(4)), Q(2))
        self.assertEqual(folded_coordinate(Q(-2), Q(4)), Q(2))
        # 整圈等价输入折叠到同一代表。
        self.assertEqual(folded_coordinate(Q(9), Q(4)), folded_coordinate(Q(1), Q(4)))

    def test_full_turn_readings_identical_error(self):
        s = spec('e1', (4, 6), (1, 1))
        r1 = Reading('e1', (Q(1), Q(2)))
        r2 = Reading('e1', (Q(1) + 3 * 4, Q(2) - 2 * 6))
        position = (Q(3), Q(5))
        self.assertEqual(s.error(position, r1.values), s.error(position, r2.values))


def _two_endpoint_request(reports=(), box=((-3, 3),)):
    basis = Basis(((2,),))  # 格点 = 偶数
    endpoints = (spec('e1', (4,), (1,)), spec('e2', (6,), (2,)))
    return LocalizationRequest('r1', basis, box, endpoints, (Q(1), Q(3)), reports)


class LocalizationTest(unittest.TestCase):
    def test_weighted_fusion_picks_box_minimizer(self):
        # e1 读数 1（周期4），e2 读数 2（周期6），盒内偶数格点。
        request = _two_endpoint_request(
            (Reading('e1', (Q(1),)), Reading('e2', (Q(2),))))
        report = localize(request)
        self.assertEqual(report.status, 'complete')
        loc = report.localization
        # 独立逐点复算联合误差，确认枚举结果。
        best = None
        best_ids = set()
        for k in range(-3, 4):
            x = 2 * k
            e1 = spec('e1', (4,), (1,)).error((x,), (Q(1),))
            e2 = spec('e2', (6,), (2,)).error((x,), (Q(2),))
            joint = Q(1) * e1 + Q(3) * e2
            if best is None or joint < best:
                best, best_ids = joint, {(k,)}
            elif joint == best:
                best_ids.add((k,))
        self.assertEqual(loc.joint_error, best)
        self.assertEqual({c.identity for c in loc.candidates}, best_ids)
        for candidate in loc.candidates:
            self.assertEqual(candidate.ambient, (2 * candidate.coefficients[0],))

    def test_ties_all_delivered_in_identity_order(self):
        basis = Basis(((1,),))
        endpoints = (spec('e1', (10,), (1,)),)
        # 半整数读数 1/2：格点 0 与 1 都距 1/2，折返误差相同 -> 并列。
        request = LocalizationRequest(
            'tie', basis, ((0, 2),), endpoints, (Q(1),),
            (Reading('e1', (Q(1, 2),)),))
        report = localize(request)
        identities = [c.identity for c in report.localization.candidates]
        self.assertEqual(identities, sorted(identities))
        self.assertEqual(len(identities), 2)
        self.assertEqual({c.joint_error for c in report.localization.candidates},
                         {Q(1, 4)})  # 权重1 * (1/2)^2

    def test_missing_report_flagged_and_nonblocking(self):
        request = _two_endpoint_request((Reading('e1', (Q(1),)),))
        report = localize(request)
        self.assertEqual(report.status, NO_VALID_REPORT)
        self.assertEqual(report.missing_endpoints, ('e2',))
        # 另一条独立请求不受影响。
        other = _two_endpoint_request(
            (Reading('e1', (Q(1),)), Reading('e2', (Q(2),))))
        self.assertEqual(localize(other).status, 'complete')

    def test_empty_box_flagged(self):
        request = _two_endpoint_request(
            (Reading('e1', (Q(1),)), Reading('e2', (Q(2),))),
            box=((2, 1),))
        self.assertEqual(localize(request).status, NO_LATTICE_POINT)

    def test_duplicate_and_off_roster_reports_count_once(self):
        request = _two_endpoint_request((
            Reading('e1', (Q(1),)),
            Reading('e1', (Q(1) + 4,)),          # 整圈等价重送
            Reading('e2', (Q(2),)),
            Reading('ghost', (Q(0),)),            # 名单外
        ))
        report = localize(request)
        self.assertEqual(report.status, 'complete')
        self.assertIn('duplicate', report.note)
        baseline = localize(_two_endpoint_request(
            (Reading('e1', (Q(1),)), Reading('e2', (Q(2),)))))
        self.assertEqual(report.localization.candidates,
                         baseline.localization.candidates)


class ClassificationTest(unittest.TestCase):
    def _tie_request(self):
        basis = Basis(((1,),))
        endpoints = (spec('e1', (10,), (1,)),)
        request = LocalizationRequest(
            'c', basis, ((0, 2),), endpoints, (Q(1),),
            (Reading('e1', (Q(1, 2),)),))
        return request, localize(request)

    def test_positive_negative_ambiguous(self):
        request, report = self._tie_request()
        candidates = report.localization.candidates
        # 两候选分数可通过坐标系数 a 拉开：x=0 与 x=1。
        # 模型 score = a*x + bias，误差系数 0。
        def model(a, bias, threshold=Q(1, 2)):
            return Classifier((a,), (Q(0),), bias, threshold, ('e1',))

        # bias=1: 分数 {1,2}，全部 >= 1/2 -> 正。
        positive = classify(report, model(Q(1), Q(1)))
        self.assertEqual(positive.verdict, Verdict.POSITIVE)
        self.assertEqual((positive.score_lower, positive.score_upper), (Q(1), Q(2)))
        # bias=0: 分数 {0,1}，跨 1/2 -> 歧义，且 1 恰好达门槛也不能判正。
        ambiguous = classify(report, model(Q(1), Q(0)))
        self.assertEqual(ambiguous.verdict, Verdict.AMBIGUOUS)
        # bias=-2: 分数 {-2,-1}，全部严格 < 1/2 -> 负。
        negative = classify(report, model(Q(1), Q(-2)))
        self.assertEqual(negative.verdict, Verdict.NEGATIVE)
        self.assertEqual(len(candidates), 2)

    def test_error_coefficients_enter_score(self):
        request, report = self._tie_request()
        # score = b * err + bias；两候选误差相同（1/4）。
        clf = Classifier((Q(0),), (Q(2),), Q(3), Q(7, 2), ('e1',))
        result = classify(report, clf)
        self.assertEqual(set(result.by_identity().values()), {Q(7, 2)})
        self.assertEqual(result.verdict, Verdict.POSITIVE)  # 等于门槛判正

    def test_not_classifiable_states(self):
        request = _two_endpoint_request()
        missing = localize(request)
        result = classify(missing, Classifier((Q(0),), (Q(0), Q(0)), Q(0), Q(0),
                                              ('e1', 'e2')))
        self.assertEqual(result.verdict, Verdict.NOT_CLASSIFIABLE)
        self.assertEqual(result.status, NO_VALID_REPORT)


class InboxTest(unittest.TestCase):
    def test_reorder_station_swap_and_resend_match_centralized(self):
        basis = Basis(((2, 1), (0, 3)))
        endpoints = (spec('e1', (4, 8), (1, 2)), spec('e2', (6, 10), (3, 1)))
        request = LocalizationRequest(
            'inbox', basis, ((-2, 2), (-2, 2)), endpoints, (Q(1, 2), Q(2, 3)))
        payload = {'e1': (Q(1), Q(7)), 'e2': (Q(5), Q(3))}
        centralized = LocalizationRequest(
            request.request_id, basis, request.box, endpoints, request.weights,
            (Reading('e1', payload['e1']), Reading('e2', payload['e2'])))
        expected = localize(centralized).localization.candidates

        # 乱序、换站、整圈平移后重送。
        records = [
            ReportRecord('inbox', 'e2', (Q(5) + 6, Q(3) - 10), station_id='B', sequence=2),
            ReportRecord('inbox', 'e1', payload['e1'], station_id='A', sequence=1),
            ReportRecord('inbox', 'e1', payload['e1'], station_id='C', sequence=3),
            ReportRecord('other', 'e1', payload['e1']),
        ]
        inbox = Inbox([request])
        accepted = [inbox.add(record) for record in records]
        self.assertEqual(accepted, [True, True, False, False])
        self.assertTrue(inbox.is_complete('inbox'))
        rebuilt = LocalizationRequest(
            request.request_id, basis, request.box, endpoints, request.weights,
            inbox.readings('inbox'))
        self.assertEqual(localize(rebuilt).localization.candidates, expected)

        unique, duplicates = dedupe_reports(records[:3], {s.endpoint_id: s for s in endpoints})
        self.assertEqual(len(unique), 2)
        self.assertEqual(len(duplicates), 1)


class ReconcileTest(unittest.TestCase):
    def setUp(self):
        self.request = _two_endpoint_request(
            (Reading('e1', (Q(1),)), Reading('e2', (Q(2),))))
        self.good_loc = localize(self.request)
        self.clf = Classifier((Q(1),), (Q(0), Q(0)), Q(0), Q(2), ('e1', 'e2'))
        self.good_cls = classify(self.good_loc, self.clf)

    def test_clean_handoff_passes(self):
        result = reconcile(self.request, self.good_loc, self.good_cls, self.clf)
        self.assertTrue(result.passed)
        self.assertEqual(result.expected_identities,
                         result.localization_identities)
        self.assertEqual(result.localization_identities,
                         result.classification_identities)

    def _tampered_localization(self):
        loc = self.good_loc.localization
        candidates = list(loc.candidates)
        extra = Candidate((99,), (198,),
                          tuple((eid, Q(0)) for eid in loc.endpoint_order), Q(0))
        bad = Localization('r1', tuple(candidates) + (extra,),
                           loc.endpoint_order, loc.basis_columns,
                           loc.joint_error, loc.status)
        return LocalizationReport('r1', 'complete', bad)

    def test_extra_candidate_is_localization_fault(self):
        bad_loc = self._tampered_localization()
        result = reconcile(self.request, bad_loc, self.good_cls, self.clf)
        self.assertFalse(result.passed)
        self.assertFalse(result.localization_ok)
        self.assertTrue(result.classification_ok)
        self.assertTrue(any(f.code == 'extra_candidate' for f in result.findings))

    def test_undelivered_candidate_is_classification_fault(self):
        # 分类端套用了未交付身份 (99,)。
        bad_scores = self.good_cls.candidate_scores + (((99,), Q(7)),)
        bad_cls = type(self.good_cls)(
            'r1', Verdict.POSITIVE, Q(0), Q(7), Q(2),
            tuple(bad_scores), tuple(i for i, _ in bad_scores), 'complete')
        result = reconcile(self.request, self.good_loc, bad_cls, self.clf)
        self.assertTrue(result.localization_ok)
        self.assertFalse(result.classification_ok)
        self.assertTrue(any(f.code == 'undelivered_candidate' for f in result.findings))

    def test_wrong_verdict_even_if_coincidentally_same_label_checked(self):
        # 篡改分数上下界但保留类别标签：仍必须判分类有误。
        bad_cls = type(self.good_cls)(
            'r1', self.good_cls.verdict, self.good_cls.score_lower - 10,
            self.good_cls.score_upper + 10, self.good_cls.threshold,
            self.good_cls.candidate_scores, self.good_cls.used_identities, 'complete')
        result = reconcile(self.request, self.good_loc, bad_cls, self.clf)
        self.assertFalse(result.classification_ok)
        codes = {f.code for f in result.findings}
        self.assertIn('lower_bound_mismatch', codes)
        self.assertIn('upper_bound_mismatch', codes)

    def test_foreign_request_reuse_flagged(self):
        foreign = type(self.good_cls)(
            'r-other', self.good_cls.verdict, self.good_cls.score_lower,
            self.good_cls.score_upper, self.good_cls.threshold,
            self.good_cls.candidate_scores, self.good_cls.used_identities, 'complete')
        result = reconcile(self.request, self.good_loc, foreign, self.clf)
        self.assertTrue(any(f.code == 'request_mismatch' and
                            f.source == 'classification' for f in result.findings))

    def test_endpoint_error_tamper_is_localization_fault(self):
        loc = self.good_loc.localization
        candidate = loc.candidates[0]
        wrong_errors = tuple(
            (eid, err + (Q(1) if eid == 'e1' else Q(0)))
            for eid, err in candidate.endpoint_errors)
        tampered = Candidate(candidate.coefficients, candidate.ambient,
                             wrong_errors, candidate.joint_error)
        bad_loc = LocalizationReport(
            'r1', 'complete',
            Localization('r1', (tampered,), loc.endpoint_order,
                         loc.basis_columns, loc.joint_error, loc.status))
        passed, findings = verify_localization(self.request, bad_loc)
        self.assertFalse(passed)
        self.assertTrue(any(f.code in ('endpoint_error_mismatch', 'missing_tied_candidate')
                            for f in findings))


if __name__ == '__main__':
    unittest.main(verbosity=2)
