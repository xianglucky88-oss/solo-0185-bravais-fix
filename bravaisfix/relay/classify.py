"""部署模型的有理分数与批判类。

模型对每个候选物理格点给出一个有理分数::

    score = bias + Σ_k a_k * x_k + Σ_e b_e * err_e

其中 ``x_k`` 是候选的物理坐标系数（环境坐标），``err_e`` 是定位端交付的
逐端折返误差，系数与偏置全部为声明的有理数。一条请求存在并列候选时，
以全部候选分数的最小值/最大值作为该请求的分数上下界：

* 全部分数达到门槛（``score >= threshold``）判正；
* 全部严格低于门槛（``score < threshold``）判负；
* 同时存在门槛两侧（含恰好等于门槛的并列）判歧义。
"""
from dataclasses import dataclass
from fractions import Fraction

from ..numbers import rational
from .localize import COMPLETE, Candidate, Localization


class Verdict:
    POSITIVE = 'positive'
    NEGATIVE = 'negative'
    AMBIGUOUS = 'ambiguous'
    NOT_CLASSIFIABLE = 'not_classifiable'

    ALL = (POSITIVE, NEGATIVE, AMBIGUOUS, NOT_CLASSIFIABLE)


@dataclass(frozen=True)
class Classifier:
    """部署端声明的线性有理模型与门槛。"""

    coordinate_coefficients: tuple
    error_coefficients: tuple
    bias: Fraction
    threshold: Fraction
    endpoint_order: tuple

    def __post_init__(self):
        coordinate_coefficients = tuple(map(rational, self.coordinate_coefficients))
        error_coefficients = tuple(map(rational, self.error_coefficients))
        if not coordinate_coefficients:
            raise ValueError('declared physical coordinate coefficients required')
        if len(error_coefficients) != len(self.endpoint_order):
            raise ValueError('one error coefficient per roster endpoint required')
        if len(set(self.endpoint_order)) != len(self.endpoint_order):
            raise ValueError('endpoint order must not contain duplicates')
        object.__setattr__(self, 'coordinate_coefficients', coordinate_coefficients)
        object.__setattr__(self, 'error_coefficients', error_coefficients)
        object.__setattr__(self, 'bias', rational(self.bias))
        object.__setattr__(self, 'threshold', rational(self.threshold))

    def score(self, candidate):
        return score_candidate(candidate, self)


def score_candidate(candidate, classifier):
    """按声明模型独立计算单个候选的有理分数。"""
    if not isinstance(candidate, Candidate):
        raise TypeError('expected a localization Candidate')
    if len(candidate.ambient) != len(classifier.coordinate_coefficients):
        raise ValueError('coordinate coefficient dimension mismatch')
    error_map = dict(candidate.endpoint_errors)
    if set(error_map) != set(classifier.endpoint_order):
        raise ValueError('candidate endpoint errors do not match classifier roster')
    score = classifier.bias
    score += sum(coefficient * coordinate
                 for coefficient, coordinate in zip(classifier.coordinate_coefficients,
                                                     candidate.ambient, strict=True))
    score += sum(coefficient * error_map[endpoint_id]
                 for coefficient, endpoint_id in zip(classifier.error_coefficients,
                                                      classifier.endpoint_order, strict=True))
    return score


@dataclass(frozen=True)
class Classification:
    """分类端对一条请求的实际交接内容。"""

    request_id: str
    verdict: str
    score_lower: Fraction | None
    score_upper: Fraction | None
    threshold: Fraction | None
    candidate_scores: tuple
    used_identities: tuple
    status: str

    def by_identity(self):
        return {identity: score for identity, score in self.candidate_scores}


def classify(report_or_localization, classifier):
    """对定位交付逐候选打分并给出批判类。

    输入接受 :class:`~bravaisfix.relay.localize.LocalizationReport` 或
    :class:`Localization`；缺有效回报或盒内无格点时返回不可判类结果，
    分类端不得自行编造候选。
    """
    from .localize import LocalizationReport

    if isinstance(report_or_localization, LocalizationReport):
        report = report_or_localization
        if report.status != COMPLETE:
            return Classification(
                report.request_id, Verdict.NOT_CLASSIFIABLE, None, None, None,
                (), (), report.status)
        localization = report.localization
    else:
        localization = report_or_localization
    if not isinstance(localization, Localization) or localization.status != COMPLETE:
        raise TypeError('a complete Localization is required to classify')
    if localization.endpoint_order != tuple(classifier.endpoint_order):
        raise ValueError('classifier endpoint order must match the localization roster')

    scored = tuple(sorted(
        ((candidate.coefficients, classifier.score(candidate)) for candidate in
         localization.candidates), key=lambda pair: pair[0]))
    lower = min(score for _, score in scored)
    upper = max(score for _, score in scored)
    threshold = classifier.threshold
    if lower >= threshold:
        verdict = Verdict.POSITIVE
    elif upper < threshold:
        verdict = Verdict.NEGATIVE
    else:
        verdict = Verdict.AMBIGUOUS
    return Classification(
        localization.request_id, verdict, lower, upper, threshold,
        scored, tuple(identity for identity, _ in scored), COMPLETE)
