"""Run an offline, deterministic lattice workflow."""
from fractions import Fraction as Q
import sys
from . import Basis, Constraints, Metric, Problem, bounded, nearest, shortest, BallSearch
from .affine import solve_offset
from .ambiguity import ties
from .brute import box_reference
from .compare import compare
from .congruence import Congruence
from .fusion import fit_shared
from .geometry_report import decompose_distance
from .portfolio import portfolio
from .precision import scaled_distances
from .rivals import runner_up
from .squarefree import primitive
from .symmetry import opposite_pairs
from .verify import verify


def run(name):
    basis = Basis(((7, 1, 0), (42, 7, 0)))
    problem = Problem(basis, (Q(11, 2), Q(3, 2), 2), Metric((1, 2, 3)))
    reference = box_reference(problem, (range(-30, 31), range(-8, 9)))
    if name == 'closest':
        result = nearest(problem)
        assert result.candidates[0] == reference[0] and verify(problem, result)
        print(result.candidates[0], compare(problem))
    elif name == 'restricted':
        constraints = Constraints(((-6, 6), (-4, 4)), (Congruence((1, 1), 3, 2),))
        result = bounded(problem, 150, constraints=constraints)
        assert result.certificate.complete and verify(problem, result, constraints)
        assert result.candidates == tuple(p for p in reference if p.distance <= 150 and constraints.accepts(p.coefficients))
        print(result)
    elif name == 'shortest':
        result = shortest(basis)
        pairs, cert = opposite_pairs(basis, result.candidates[0].distance)
        assert cert.complete and pairs and primitive(result.candidates[0].coefficients)[0] == 1
        print(pairs)
    elif name == 'ties':
        tied = Problem(Basis(((2,),)), (1,))
        result = ties(tied)
        report, gap = runner_up(tied, 2)
        assert result.candidates == report.candidates and gap == 0
        print(scaled_distances(p.distance for p in result.candidates))
    elif name == 'limits':
        reports, remaining = portfolio([problem, problem], 0)
        assert remaining == 0 and all(not r.certificate.complete and verify(problem, r) for r in reports)
        print(reports[0].certificate)
    elif name == 'shared':
        result = fit_shared(basis, ((problem.target, 2), (problem.target, 1)), problem.metric)
        shifted, cert = solve_offset(problem, (6, -1))
        assert cert.complete and result.candidates == shifted
        print(decompose_distance(problem, shifted[0].ambient))
    elif name == 'frontier':
        options = Constraints(modular=(Congruence((1, 0), 6, 5),))
        search = BallSearch(problem, 30, constraints=options, limit=3)
        result = search.advance(2)
        while not result.certificate.complete:
            result = search.advance(2)
        assert result.candidates == bounded(problem, 30, constraints=options, limit=3).candidates
        print(result.certificate)
    else:
        raise ValueError(name)


if __name__ == '__main__':
    run(sys.argv[1])
