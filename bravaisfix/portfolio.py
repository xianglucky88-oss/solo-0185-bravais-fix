"""Independent targets on one lattice with a single global branch allowance."""
from .budget import Budget
from .nearest import nearest


def portfolio(problems, max_nodes):
    remaining = Budget(max_nodes).limit
    results = []
    for problem in problems:
        report = nearest(problem, max_nodes=remaining)
        remaining -= report.certificate.visited
        results.append(report)
    return tuple(results), remaining
