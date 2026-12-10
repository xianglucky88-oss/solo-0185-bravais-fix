"""Basis geometry for evaluating the cost of enumeration preconditioning."""
from math import prod
from .orthogonal import decompose


def geometry(basis, metric):
    gs = decompose(basis, metric)
    volume2 = prod(gs.norms)
    length_product = prod(metric.dot(column, column) for column in basis.columns)
    return {'volume2': volume2, 'defect2': length_product / volume2,
            'orthogonal_norms': gs.norms}
