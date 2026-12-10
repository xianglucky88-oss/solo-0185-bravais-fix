"""Reconcile a reduced search with its unmodified-basis counterpart."""
from .nearest import nearest
from .quality import geometry


def compare(problem, max_nodes=100000):
    raw = nearest(problem, max_nodes=max_nodes, reduction=False)
    reduced = nearest(problem, max_nodes=max_nodes, reduction=True)
    both_exact = raw.certificate.complete and reduced.certificate.complete
    return {'exact_agreement': raw.candidates == reduced.candidates if both_exact else None,
            'visited': (raw.certificate.visited, reduced.certificate.visited),
            'defect2': (geometry(raw.reduction.basis, problem.metric)['defect2'],
                        geometry(reduced.reduction.basis, problem.metric)['defect2'])}
