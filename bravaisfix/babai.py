"""Obtain a finite initial radius by backward nearest-plane rounding."""
from .center import center
from .numbers import nearest_integer


def nearest_plane(gs, projection):
    suffix = [0] * len(gs.norms)
    for level in reversed(range(len(suffix))):
        suffix[level] = nearest_integer(center(gs, projection, suffix, level))
    return tuple(suffix)
