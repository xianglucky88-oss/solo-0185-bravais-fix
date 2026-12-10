"""Exact scalar conversions for distance and interval arithmetic."""
from fractions import Fraction
from math import isqrt


def rational(value):
    if isinstance(value, bool) or not isinstance(value, (int, Fraction)):
        raise TypeError('expected an integer or a Fraction')
    return Fraction(value)


def nearest_integer(value):
    return (value + Fraction(1, 2)).__floor__()


def integer_interval(center, radius2):
    if radius2 < 0:
        return range(0)
    denominator = center.denominator
    span = isqrt((radius2 * denominator**2).__floor__())
    return range(-((span - center.numerator) // denominator),
                 (center.numerator + span) // denominator + 1)
