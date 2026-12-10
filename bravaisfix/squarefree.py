"""Determine the primitive integer direction of a nonzero lattice vector."""
from math import gcd


def primitive(coefficients):
    factor = gcd(*coefficients)
    if factor == 0:
        raise ValueError('zero vector has no primitive direction')
    return factor, tuple(value // factor for value in coefficients)
