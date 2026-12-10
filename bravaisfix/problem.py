"""Normalize a target and a metric against one integer lattice."""
from dataclasses import dataclass
from .metric import Metric
from .numbers import rational


@dataclass(frozen=True)
class Problem:
    basis: object
    target: tuple
    metric: Metric | None = None

    def __post_init__(self):
        target = tuple(map(rational, self.target))
        metric = self.metric if self.metric is not None else Metric((1,) * self.basis.ambient)
        if len(target) != self.basis.ambient or len(metric.weights) != len(target):
            raise ValueError('target or metric dimension mismatch')
        object.__setattr__(self, 'target', target)
        object.__setattr__(self, 'metric', metric)
