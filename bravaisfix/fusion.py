"""Reduce observations with a shared latent lattice coordinate to a weighted target."""
from .nearest import nearest
from .numbers import rational
from .problem import Problem


def fit_shared(basis, observations, metric=None, max_nodes=100000):
    rows = tuple((tuple(map(rational, point)), rational(w)) for point, w in observations)
    if not rows or any(len(point) != basis.ambient or w <= 0 for point, w in rows):
        raise ValueError('expected positive weighted ambient observations')
    mass = sum(w for _, w in rows)
    target = tuple(sum(w * point[i] for point, w in rows) / mass for i in range(basis.ambient))
    return nearest(Problem(basis, target, metric), max_nodes=max_nodes)
