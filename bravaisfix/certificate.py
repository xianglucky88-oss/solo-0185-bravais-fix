"""Record what a bounded run can certify, including early termination."""
from dataclasses import dataclass
from fractions import Fraction


@dataclass(frozen=True)
class Certificate:
    initial_radius2: Fraction
    final_radius2: Fraction
    outside_span2: Fraction
    visited: int
    accepted: int
    complete: bool
    open_lower_bound: Fraction | None


@dataclass(frozen=True)
class SearchResult:
    candidates: tuple
    certificate: Certificate
    reduction: object
