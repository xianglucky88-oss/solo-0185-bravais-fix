"""Exact vector operations on coordinates with strict dimensions."""
from fractions import Fraction


def dot(left, right):
    return sum((a * b for a, b in zip(left, right, strict=True)), Fraction())


def subtract(left, right, factor=1):
    return tuple(a - factor * b for a, b in zip(left, right, strict=True))
