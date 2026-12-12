"""量程边界绕回读数的折返平方误差（精确有理）。

每个采集端在每个环境坐标上有一个正有理周期 ``T``：读数 ``r`` 与物理坐标
``x`` 等价当且仅当 ``x - r`` 是 ``T`` 的整数倍。端上读数允许整体移动任意
整数圈，因此单坐标残差先折算到周期上的最短代表，再按该端声明的度量求
加权平方和。整圈等价的读数由此得到完全相同的折返误差。
"""
from dataclasses import dataclass
from fractions import Fraction

from ..metric import Metric
from ..numbers import rational


def _positive_rational(value, name):
    value = rational(value)
    if value <= 0:
        raise ValueError(f'{name} must be positive')
    return value


def folded_coordinate(value, period):
    """把 ``value`` 折算到周期区间 ``(-T/2, T/2]`` 内的唯一代表。

    两端等距时（残差恰为半周期）取正半周期，保证对同一差值结果唯一确定，
    不依赖读数从哪一侧绕回。
    """
    period = _positive_rational(period, 'period')
    value = rational(value)
    # 标准余数落在 [0, T)，再把超过半周期的部分折回。
    residue = value - (value / period).__floor__() * period
    if residue * 2 > period:
        residue -= period
    return residue


def wrapped_distance(position, reading, periods, metric):
    """单个采集端在候选物理点上的折返平方误差。

    position  候选物理格点的环境坐标（有理向量）。
    reading   该端绕回后的读数（有理向量）。
    periods   逐坐标正有理周期。
    metric    该端声明的现有度量（正对角权重）。
    """
    position = tuple(map(rational, position))
    reading = tuple(map(rational, reading))
    periods = tuple(rational(period) for period in periods)
    if not (len(position) == len(reading) == len(periods) == len(metric.weights)):
        raise ValueError('folded distance dimension mismatch')
    if any(period <= 0 for period in periods):
        raise ValueError('periods must be positive')
    residual = tuple(folded_coordinate(x - r, period)
                     for x, r, period in zip(position, reading, periods, strict=True))
    return metric.dot(residual, residual), residual


def folded_error(position, reading, periods, metric):
    """只返回折返平方误差（:func:`wrapped_distance` 的标量形式）。"""
    return wrapped_distance(position, reading, periods, metric)[0]


@dataclass(frozen=True)
class EndpointSpec:
    """采集端的静态声明：逐坐标周期与该端的现有度量。"""

    endpoint_id: str
    periods: tuple
    metric: Metric

    def __post_init__(self):
        periods = tuple(_positive_rational(period, 'period') for period in self.periods)
        if not isinstance(self.metric, Metric):
            raise TypeError('metric must be a bravaisfix Metric')
        if len(periods) != len(self.metric.weights):
            raise ValueError('period/metric dimension mismatch')
        object.__setattr__(self, 'periods', periods)

    @property
    def ambient(self):
        return len(self.periods)

    def error(self, position, reading):
        reading = tuple(map(rational, reading))
        if len(reading) != self.ambient:
            raise ValueError('reading dimension mismatch')
        return folded_error(position, reading, self.periods, self.metric)


@dataclass(frozen=True)
class Reading:
    """一次采集回报的载荷；同内容重送由收报层按身份去重。"""

    endpoint_id: str
    values: tuple

    def __post_init__(self):
        object.__setattr__(self, 'values', tuple(map(rational, self.values)))

    def equivalent_under(self, spec):
        """该读数自身整圈平移后的规范代表，用于跨站/乱序一致性核验。"""
        if spec.endpoint_id != self.endpoint_id or spec.ambient != len(self.values):
            raise ValueError('reading does not match endpoint spec')
        return tuple(folded_coordinate(value, period)
                     for value, period in zip(self.values, spec.periods, strict=True))
