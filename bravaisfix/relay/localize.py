"""盒内多端折返读数的联合加权定位（精确有理）。

一条请求声明整数基、原格基闭坐标盒、参与本请求的采集端名单与正有理权重。
定位在盒内枚举全部物理格点，对每个候选逐端求折返平方误差，并以请求权重
求和得到联合加权误差。联合误差取最小值的全部格点（含并列）都要交付，
候选以原格基系数（物理格点身份）作为稳定身份并按字典序输出，使换站、
乱序或重复收报后的结果与集中处理完全一致。
"""
from dataclasses import dataclass, field
from fractions import Fraction
from itertools import product

from ..basis import Basis
from ..coordinates import combine
from ..numbers import rational
from .wraparound import EndpointSpec, Reading

NO_VALID_REPORT = 'no_valid_report'
NO_LATTICE_POINT = 'no_lattice_point'
COMPLETE = 'complete'


@dataclass(frozen=True)
class LocalizationRequest:
    """一次定位请求的静态声明。"""

    request_id: str
    basis: Basis
    box: tuple
    endpoints: tuple
    weights: tuple
    reports: tuple = ()

    def __post_init__(self):
        if not isinstance(self.basis, Basis):
            raise TypeError('basis must be a bravaisfix Basis')
        rank = self.basis.rank
        normalized_box = tuple((int(low), int(high)) for low, high in self.box)
        if len(normalized_box) != rank:
            raise ValueError('box must give one closed integer interval per basis coordinate')
        normalized_endpoints = tuple(self.endpoints)
        if not normalized_endpoints or any(
                not isinstance(spec, EndpointSpec) for spec in normalized_endpoints):
            raise ValueError('request needs at least one endpoint specification')
        if any(spec.ambient != self.basis.ambient for spec in normalized_endpoints):
            raise ValueError('endpoint ambient dimension must match basis')
        if len(set(spec.endpoint_id for spec in normalized_endpoints)) != \
                len(normalized_endpoints):
            raise ValueError('duplicate endpoint in request roster')
        normalized_weights = tuple(rational(weight) for weight in self.weights)
        if (len(normalized_weights) != len(normalized_endpoints) or
                any(weight <= 0 for weight in normalized_weights)):
            raise ValueError('one positive rational weight per endpoint required')
        normalized_reports = tuple(self.reports)
        for report in normalized_reports:
            if not isinstance(report, Reading):
                raise TypeError('reports must be Reading instances')
        object.__setattr__(self, 'box', normalized_box)
        object.__setattr__(self, 'endpoints', normalized_endpoints)
        object.__setattr__(self, 'weights', normalized_weights)
        object.__setattr__(self, 'reports', normalized_reports)

    @property
    def endpoint_index(self):
        return {spec.endpoint_id: spec for spec in self.endpoints}


@dataclass(frozen=True)
class Candidate:
    """盒内一个物理格点及其逐端折返误差。"""

    coefficients: tuple
    ambient: tuple
    endpoint_errors: tuple
    joint_error: Fraction

    @property
    def identity(self):
        """物理格点身份 = 原格基整数系数。"""
        return self.coefficients


@dataclass(frozen=True)
class Localization:
    """定位端对一条已收齐请求的交付内容。"""

    request_id: str
    candidates: tuple
    endpoint_order: tuple
    basis_columns: tuple
    joint_error: Fraction | None = None
    status: str = COMPLETE

    def by_identity(self):
        return {candidate.coefficients: candidate for candidate in self.candidates}


@dataclass(frozen=True)
class LocalizationReport:
    """定位端实际报告（含未收齐/空盒等非完整状态），供交接核对使用。"""

    request_id: str
    status: str
    localization: Localization | None = None
    missing_endpoints: tuple = ()
    note: str = ''


def _valid_reports(request):
    """按端归并回报：同端重送只计一次，名单外回报忽略，缺报名单单独返回。"""
    specs = request.endpoint_index
    chosen = {}
    rejected_duplicates = []
    for report in request.reports:
        spec = specs.get(report.endpoint_id)
        if spec is None:
            # 不属于本请求采集端名单的回报不参与定位，也不阻塞其他请求。
            continue
        if report.endpoint_id in chosen:
            rejected_duplicates.append(report)
            continue
        if len(report.values) != spec.ambient:
            raise ValueError(f'report from {report.endpoint_id} has wrong dimension')
        chosen[report.endpoint_id] = (spec, report)
    missing = tuple(spec.endpoint_id for spec in request.endpoints
                    if spec.endpoint_id not in chosen)
    return chosen, missing, tuple(rejected_duplicates)


def localize(request, *, max_points=1_000_000):
    """对一条请求执行盒内精确枚举定位，返回 :class:`LocalizationReport`。

    缺任一有效采集回报时标记 :data:`NO_VALID_REPORT`（一条缺报不阻塞其他请求，
    由调用方逐条处理）；闭盒无格点时标记 :data:`NO_LATTICE_POINT`。
    """
    if not isinstance(request, LocalizationRequest):
        raise TypeError('expected a LocalizationRequest')
    chosen, missing, duplicates = _valid_reports(request)
    if missing:
        return LocalizationReport(
            request.request_id, NO_VALID_REPORT, missing_endpoints=missing,
            note='missing valid reports for: ' + ', '.join(missing))

    rank = request.basis.rank
    ranges = tuple(range(low, high + 1) for low, high in request.box)
    total = 1
    for span in ranges:
        total *= len(span)
    if total == 0:
        return LocalizationReport(request.request_id, NO_LATTICE_POINT,
                                  note='closed coefficient box contains no lattice point')
    if total > max_points:
        raise ValueError(f'box enumeration exceeds point budget ({total} > {max_points})')

    ordered_endpoints = tuple(request.endpoints)
    weight_by_id = dict(zip((s.endpoint_id for s in ordered_endpoints), request.weights, strict=True))
    best = []
    best_joint = None
    for coefficients in product(*ranges):
        position = combine(request.basis.columns, coefficients)
        endpoint_errors = []
        joint = Fraction(0)
        for spec in ordered_endpoints:
            report = chosen[spec.endpoint_id][1]
            error = spec.error(position, report.values)
            endpoint_errors.append((spec.endpoint_id, error))
            joint += weight_by_id[spec.endpoint_id] * error
        candidate = Candidate(tuple(coefficients), tuple(position),
                              tuple(endpoint_errors), joint)
        if best_joint is None or joint < best_joint:
            best_joint = joint
            best = [candidate]
        elif joint == best_joint:
            best.append(candidate)

    # 身份字典序输出，保证与输入顺序、回报到达顺序无关。
    best.sort(key=lambda candidate: candidate.coefficients)
    localization = Localization(
        request.request_id, tuple(best),
        tuple(spec.endpoint_id for spec in ordered_endpoints),
        tuple(request.basis.columns), best_joint, COMPLETE)
    note = f'{len(duplicates)} duplicate report(s) deduplicated' if duplicates else ''
    return LocalizationReport(request.request_id, COMPLETE, localization, note=note)
