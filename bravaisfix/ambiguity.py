"""Find all minimizers with one budget and preserve the known optimum on cutoff."""
from dataclasses import replace
from .bounded import bounded
from .nearest import nearest


def ties(problem, *, max_nodes=100000):
    first = nearest(problem, max_nodes=max_nodes)
    if not first.certificate.complete:
        return first
    witness = first.candidates[0]
    final = bounded(problem, witness.distance, max_nodes=max_nodes - first.certificate.visited)
    candidates = tuple(sorted(set(final.candidates) | {witness}))
    certificate = replace(final.certificate,
                          visited=first.certificate.visited + final.certificate.visited,
                          accepted=final.certificate.accepted + (witness not in final.candidates))
    return replace(final, candidates=candidates, certificate=certificate)
