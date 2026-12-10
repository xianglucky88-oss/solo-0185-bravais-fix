"""Closed intervals and modular filters evaluated in the caller's basis."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Constraints:
    intervals: tuple = ()
    modular: tuple = ()
    exclude_zero: bool = False

    def __post_init__(self):
        intervals = tuple(tuple(pair) for pair in self.intervals)
        for low, high in intervals:
            if any(x is not None and type(x) is not int for x in (low, high)):
                raise ValueError('interval bounds must be integers or None')
            if low is not None and high is not None and low > high:
                raise ValueError('empty coefficient interval')
        object.__setattr__(self, 'intervals', intervals)
        object.__setattr__(self, 'modular', tuple(self.modular))

    def validate(self, rank):
        if ((self.intervals and len(self.intervals) != rank) or
                any(len(rule.weights) != rank for rule in self.modular)):
            raise ValueError('constraint dimension mismatch')

    def accepts(self, coefficients):
        if self.exclude_zero and not any(coefficients):
            return False
        return all((low is None or x >= low) and (high is None or x <= high)
                   for x, (low, high) in zip(coefficients, self.intervals)) and all(
                       rule.accepts(coefficients) for rule in self.modular)
