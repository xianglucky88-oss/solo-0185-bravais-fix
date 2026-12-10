"""Project caller-coordinate congruences into each search level."""
from dataclasses import dataclass
from math import gcd


def intersect(left, right):
    """Intersect two integer progressions, including non-coprime periods."""
    a, step = left
    b, other = right
    common = gcd(step, other)
    if (b - a) % common:
        return None
    quotient = other // common
    offset = (b - a) // common * pow(step // common, -1, quotient) % quotient
    period = step * quotient
    return (a + step * offset) % period, period


@dataclass(frozen=True)
class ResidueRule:
    weights: tuple
    prefix_divisors: tuple
    residue: int

    @classmethod
    def project(cls, rule, transform):
        weights = tuple(sum(a * b for a, b in zip(rule.weights, column, strict=True))
                        for column in transform)
        divisor = rule.modulus
        divisors = []
        for weight in weights:
            divisors.append(divisor)
            divisor = gcd(divisor, weight)
        return cls(weights, tuple(divisors), rule.residue)

    def at_level(self, level, suffix):
        divisor = self.prefix_divisors[level]
        needed = self.residue - sum(a * b for a, b in zip(self.weights[level + 1:], suffix))
        coefficient = self.weights[level]
        common = gcd(divisor, coefficient)
        if needed % common:
            return None
        period = divisor // common
        return (needed // common * pow(coefficient // common, -1, period)) % period, period


def progression(rules, level, suffix):
    result = (0, 1)
    for rule in rules:
        restriction = rule.at_level(level, suffix)
        if restriction is None:
            return None
        result = intersect(result, restriction)
        if result is None:
            return None
    return result
