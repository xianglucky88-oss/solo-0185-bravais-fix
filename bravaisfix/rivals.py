"""Bound a runner-up gap only when two distinct candidates are certified."""
from .bounded import bounded


def runner_up(problem, radius2, *, max_nodes=100000):
    report = bounded(problem, radius2, limit=2, max_nodes=max_nodes)
    gap = None
    if report.certificate.complete and len(report.candidates) == 2:
        gap = report.candidates[1].distance - report.candidates[0].distance
    return report, gap
