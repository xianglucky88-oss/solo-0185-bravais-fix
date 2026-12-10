"""Check structural validity and independently rescore every reported candidate."""
from .constraints import Constraints
from .coordinates import combine
from .objective import distance
from .unimodular import equivalent


def verify(problem, report, constraints=Constraints()):
    constraints.validate(problem.basis.rank)
    cert = report.certificate
    if not equivalent(problem.basis, report.reduction.basis, report.reduction.transform):
        return False
    candidates = report.candidates
    return (tuple(sorted(set(candidates))) == candidates and
            0 <= cert.final_radius2 <= cert.initial_radius2 and
            0 <= len(candidates) <= cert.accepted <= cert.visited and
            cert.complete == (cert.open_lower_bound is None) and
            all(constraints.accepts(point.coefficients) and
                point.ambient == combine(problem.basis.columns, point.coefficients) and
                cert.outside_span2 <= point.distance == distance(problem, point.ambient) <= cert.final_radius2
                for point in candidates))
