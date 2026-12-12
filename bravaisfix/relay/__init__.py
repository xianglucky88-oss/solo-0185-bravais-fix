"""多采集端折返读数的加权定位、有理分类与交接核对。

应用层建立在 :mod:`bravaisfix` 的精确有理运算之上，独立于格点搜索内核：
定位端枚举请求盒内的物理格点，分类端按声明的线性模型给出分数与批判类，
核对端按物理格点身份比对两份实际交接。所有算术均为精确有理数，无浮点。
"""
from .wraparound import (
    EndpointSpec,
    Reading,
    folded_coordinate,
    folded_error,
    wrapped_distance,
)
from .localize import (
    Candidate,
    Localization,
    LocalizationReport,
    LocalizationRequest,
    localize,
)
from .classify import (
    Classifier,
    Classification,
    Verdict,
    classify,
    score_candidate,
)
from .reconcile import Reconciliation, reconcile, verify_localization
from .ingest import Inbox, ReportRecord, dedupe_reports

__all__ = [
    'EndpointSpec',
    'Reading',
    'folded_coordinate',
    'folded_error',
    'wrapped_distance',
    'LocalizationRequest',
    'Localization',
    'LocalizationReport',
    'Candidate',
    'localize',
    'Classifier',
    'Classification',
    'Verdict',
    'classify',
    'score_candidate',
    'Reconciliation',
    'reconcile',
    'verify_localization',
    'Inbox',
    'ReportRecord',
    'dedupe_reports',
]
