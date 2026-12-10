"""Score a physical point in the original ambient coordinates."""
from .vector import subtract


def distance(problem, point):
    residual = subtract(point, problem.target)
    return problem.metric.dot(residual, residual)
