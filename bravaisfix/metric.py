"""Positive diagonal ambient metric shared by search and verification."""
from dataclasses import dataclass
from .numbers import rational


@dataclass(frozen=True)
class Metric:
    weights: tuple

    def __post_init__(self):
        weights = tuple(map(rational, self.weights))
        if not weights or min(weights) <= 0:
            raise ValueError('distance weights must be positive')
        object.__setattr__(self, 'weights', weights)

    def dot(self, left, right):
        return sum(w * a * b for w, a, b in zip(self.weights, left, right, strict=True))
