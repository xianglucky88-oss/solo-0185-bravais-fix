"""Choose the cross-device nearest-codeword adjudication order.

Only tie loci depend on the order: each unresolved piece carries the set of
equidistant physical codewords and is awarded to the earliest one in the
order.  The search therefore permutes only the codewords that participate in a
tie, while the rest of the deployer list is interleaved greedily to obtain the
lexicographically earliest full order.  Among all orders satisfying the
per-codeword occupancy caps and the negative false-positive cap, the order with
the largest positive true-positive mass wins; ties resolve lexicographically.
"""
from dataclasses import dataclass
from fractions import Fraction
from itertools import permutations

from .calibration import calibrate
from .cells import normalize_codeword


class NoFeasibleOrder(RuntimeError):
    """Raised when no adjudication order satisfies the deployment constraints."""


@dataclass(frozen=True)
class OrderChoice:
    order: tuple
    result: object
    rejected: tuple


def _normalized_list(codewords, deployer_list):
    codewords = frozenset(codewords)
    listed = tuple(normalize_codeword(p) for p in deployer_list)
    if frozenset(listed) != codewords:
        raise ValueError('deployer list must contain every codeword exactly once')
    if len(set(listed)) != len(listed):
        raise ValueError('deployer list contains duplicates')
    return listed


def _base_masses(records, cells, model):
    """Calibration with no order: single-winner masses plus unresolved ties."""
    return calibrate(records, cells, model, order=None)


def _evaluate(records, cells, model, order):
    return calibrate(records, cells, model, order=order)


def _cap_map(cells, occupancy_caps):
    if occupancy_caps is None:
        return {}
    if isinstance(occupancy_caps, Fraction) or isinstance(occupancy_caps, int):
        uniform = Fraction(occupancy_caps)
        return {codeword: uniform for codeword in cells.codewords}
    return {tuple(codeword): Fraction(cap)
            for codeword, cap in occupancy_caps.items()}


def _is_feasible(result, caps, false_positive_cap):
    for codeword, cap in caps.items():
        if result.occupancy.get(codeword, Fraction()) > cap:
            return False
    if false_positive_cap is not None and \
            result.fp_mass > Fraction(false_positive_cap):
        return False
    return True


def _lex_full_order(perm, tie_codewords, deployer_list):
    """Interleave the fixed tie permutation with the rest in list order."""
    tie_rank = {codeword: rank for rank, codeword in enumerate(perm)}
    full = []
    perm_index = 0
    for codeword in deployer_list:
        if codeword in tie_rank:
            while perm_index < len(perm) and perm[perm_index] in full:
                perm_index += 1
            full.append(perm[perm_index])
            perm_index += 1
        else:
            full.append(codeword)
    return tuple(full)


def choose_order(records, cells, model, deployer_list, *,
                 occupancy_caps=None, false_positive_cap=None,
                 max_permutations=1_000_000):
    """Return the optimal adjudication order or raise :class:`NoFeasibleOrder`.

    Parameters
    ----------
    records:
        Calibration records (see :mod:`bravaisfix.quant.supports`).
    cells:
        Certified :class:`~bravaisfix.quant.cells.QuantizerCells`.
    model:
        Fixed rational scoring model.
    deployer_list:
        Deployer's coverage list, giving the lexicographic reference order.
    occupancy_caps:
        Either one rational cap applied to every codeword, or a mapping from
        physical codeword to its normalized occupancy cap.
    false_positive_cap:
        Upper bound on the normalized mass of negative records judged positive.
    """
    deployer_list = _normalized_list(cells.codewords, deployer_list)
    caps = _cap_map(cells, occupancy_caps)
    fp_cap = (None if false_positive_cap is None
              else Fraction(false_positive_cap))

    base = _base_masses(records, cells, model)
    tie_codewords = frozenset(codeword
                              for piece in base.tie_pieces
                              for codeword in piece.tie)
    # Order tie codewords by their position in the deployer list so that
    # permutations are generated in lexicographic order.
    tie_ordered = tuple(codeword for codeword in deployer_list
                        if codeword in tie_codewords)

    best = None
    rejected = []
    tried = 0
    if not tie_ordered:
        candidate_orders = (deployer_list,)
    else:
        candidate_orders = (perm for perm in permutations(tie_ordered))

    for perm in candidate_orders:
        tried += 1
        if tried > max_permutations:
            raise RuntimeError('adjudication search exceeded permutation budget')
        full_order = (_lex_full_order(perm, tie_codewords, deployer_list)
                      if tie_ordered else perm)
        result = _evaluate(records, cells, model, full_order)
        if not _is_feasible(result, caps, fp_cap):
            rejected.append(full_order)
            continue
        if best is None or _prefer(result, full_order, best[1], best[0]):
            best = (full_order, result)

    if best is None:
        raise NoFeasibleOrder(
            'no adjudication order satisfies the occupancy and '
            'false-positive constraints; deployment is rejected')
    return OrderChoice(order=best[0], result=best[1], rejected=tuple(rejected))


def _prefer(result, order, best_result, best_order):
    if result.tp_mass != best_result.tp_mass:
        return result.tp_mass > best_result.tp_mass
    return order < best_order
