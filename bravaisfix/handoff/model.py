"""Core data contracts for robust online lattice handoff.

The model is additive in the original ambient space::

    R_t = R_0 + sum_{i=1..t} c_i
    Y_t = Y_0 + sum_{i=1..t} u_{s,i}
    E_t = R_t - Y_t = E_0 + sum_i (c_i - u_{s,i})

All distances and bounds are squared values under the published
:class:`bravaisfix.Metric`.  ``Codeword.vector`` is the physical lattice
vector; ``coefficients`` is its identity in the published original basis.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
import hashlib
import json
from typing import Any, Iterable, Sequence

from ..basis import Basis
from ..coordinates import combine
from ..metric import Metric

Vector = tuple[Fraction, ...]


def as_vector(value: Iterable[Any], name: str = "vector") -> Vector:
    """Convert an integer/Fraction iterable to an exact Fraction vector."""
    try:
        raw = tuple(value)
    except TypeError as exc:
        raise TypeError(f"{name} must be an iterable") from exc
    out: list[Fraction] = []
    for item in raw:
        if isinstance(item, bool) or not isinstance(item, (int, Fraction)):
            raise TypeError(f"{name} entries must be int or Fraction, got {type(item)!r}")
        out.append(Fraction(item))
    return tuple(out)


def vector_add(left: Vector, right: Vector, sign: int = 1) -> Vector:
    if len(left) != len(right):
        raise ValueError("vector dimension mismatch")
    return tuple(a + sign * b for a, b in zip(left, right, strict=True))


def vector_key(vector: Vector) -> tuple[tuple[int, int], ...]:
    return tuple((x.numerator, x.denominator) for x in vector)


def jsonable(value: Any) -> Any:
    """Convert the small exact domain model to canonical JSON data."""
    if isinstance(value, Fraction):
        return {"__fraction__": [value.numerator, value.denominator]}
    if isinstance(value, tuple):
        return [jsonable(item) for item in value]
    if isinstance(value, list):
        return [jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in sorted(value.items(), key=lambda kv: str(kv[0]))}
    if hasattr(value, "__dataclass_fields__"):
        return {
            field_name: jsonable(getattr(value, field_name))
            for field_name in sorted(value.__dataclass_fields__)
        }
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    raise TypeError(f"cannot canonicalize {type(value)!r}")


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        jsonable(value),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def sha256_hex(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def metric_distance2(metric: Metric, error: Vector) -> Fraction:
    return metric.dot(error, error)


@dataclass(frozen=True)
class Codeword:
    """A published physical codeword and its original-basis coefficients."""

    coefficients: tuple[int, ...]
    vector: Vector
    code_id: str = ""

    def __post_init__(self) -> None:
        coeff = tuple(self.coefficients)
        if not coeff or any(isinstance(x, bool) or type(x) is not int for x in coeff):
            raise TypeError("codeword coefficients must be non-empty integers")
        object.__setattr__(self, "coefficients", coeff)
        object.__setattr__(self, "vector", as_vector(self.vector, "codeword.vector"))
        if not self.code_id:
            object.__setattr__(self, "code_id", "coeff:" + ",".join(map(str, coeff)))

    @classmethod
    def from_coefficients(
        cls, basis: Basis, coefficients: Sequence[int], code_id: str = ""
    ) -> "Codeword":
        coeff = tuple(coefficients)
        if len(coeff) != basis.rank:
            raise ValueError("coefficient dimension does not match basis rank")
        physical = combine(basis.columns, coeff)
        return cls(coeff, tuple(Fraction(x) for x in physical), code_id)

    def sort_key(self) -> tuple[tuple[int, ...], str]:
        return (self.coefficients, self.code_id)


@dataclass(frozen=True)
class UpdateSequence:
    """One finite possible actual update-increment sequence."""

    sequence_id: str
    updates: tuple[Vector, ...]

    def __post_init__(self) -> None:
        if not self.sequence_id or not isinstance(self.sequence_id, str):
            raise ValueError("sequence_id must be a non-empty string")
        updates = tuple(as_vector(u, "update") for u in self.updates)
        if not updates:
            raise ValueError("a sequence must contain at least one round")
        width = len(updates[0])
        if any(len(u) != width for u in updates):
            raise ValueError("update vectors have inconsistent dimensions")
        object.__setattr__(self, "updates", updates)

    @classmethod
    def from_absolute_targets(
        cls,
        sequence_id: str,
        targets: Sequence[Sequence[Any]],
        initial_reference: Sequence[Any],
    ) -> "UpdateSequence":
        """Convert absolute per-round reference points to increments."""
        y0 = as_vector(initial_reference, "initial_reference")
        previous = y0
        increments: list[Vector] = []
        for target in targets:
            current = as_vector(target, "target")
            if len(current) != len(y0):
                raise ValueError("target dimension mismatch")
            increments.append(vector_add(current, previous, -1))
            previous = current
        return cls(sequence_id, tuple(increments))


@dataclass(frozen=True)
class Declaration:
    """Public finite declaration used by installation and verification."""

    basis: Basis
    metric: Metric
    initial_reconstruction: Vector
    initial_reference: Vector
    sequences: tuple[UpdateSequence, ...]
    codewords: tuple[tuple[Codeword, ...], ...]
    bounds2: tuple[Fraction, ...]
    cut_points: tuple[int, ...] = ()
    round_weights: tuple[Fraction, ...] | None = None
    declaration_id: str = "lattice-handover-declaration"

    def __post_init__(self) -> None:
        if not isinstance(self.basis, Basis):
            raise TypeError("basis must be a bravaisfix.Basis")
        if not isinstance(self.metric, Metric):
            raise TypeError("metric must be a bravaisfix.Metric")
        r0 = as_vector(self.initial_reconstruction, "initial_reconstruction")
        y0 = as_vector(self.initial_reference, "initial_reference")
        if len(r0) != self.basis.ambient or len(y0) != self.basis.ambient:
            raise ValueError("initial vectors must match ambient dimension")
        if len(self.metric.weights) != self.basis.ambient:
            raise ValueError("metric dimension mismatch")

        sequences = tuple(self.sequences)
        if not sequences:
            raise ValueError("at least one declared update sequence is required")
        ids = [s.sequence_id for s in sequences]
        if len(set(ids)) != len(ids):
            raise ValueError("sequence ids must be unique")
        horizon = len(sequences[0].updates)
        if any(len(s.updates) != horizon for s in sequences):
            raise ValueError("all declared sequences must have the same horizon")
        if any(len(u) != self.basis.ambient for s in sequences for u in s.updates):
            raise ValueError("update dimension mismatch")
        object.__setattr__(self, "sequences", sequences)

        codewords = tuple(tuple(cws) for cws in self.codewords)
        if len(codewords) != horizon:
            raise ValueError("one codeword set is required per round")
        for t, options in enumerate(codewords):
            if not options:
                raise ValueError(f"round {t + 1} has no available codewords")
            seen: set[tuple[int, ...]] = set()
            for code in options:
                if not isinstance(code, Codeword):
                    raise TypeError("codeword sets must contain Codeword instances")
                if len(code.coefficients) != self.basis.rank:
                    raise ValueError(f"round {t + 1} code coefficient dimension mismatch")
                expected = combine(self.basis.columns, code.coefficients)
                if tuple(code.vector) != tuple(Fraction(x) for x in expected):
                    raise ValueError(
                        f"round {t + 1} codeword {code.code_id!r} is not a lattice point "
                        "in the published original basis"
                    )
                if code.coefficients in seen:
                    raise ValueError(f"duplicate codeword coefficients in round {t + 1}")
                seen.add(code.coefficients)
        object.__setattr__(self, "codewords", codewords)

        bounds = tuple(Fraction(b) for b in self.bounds2)
        if len(bounds) != horizon or any(b < 0 for b in bounds):
            raise ValueError("bounds2 must have one nonnegative squared bound per round")
        object.__setattr__(self, "bounds2", bounds)

        cuts = tuple(sorted(set(int(k) for k in self.cut_points)))
        if any(not 0 <= k <= horizon for k in cuts):
            raise ValueError("cut points must be round boundaries in [0, horizon]")
        object.__setattr__(self, "cut_points", cuts)

        weights = self.round_weights
        if weights is not None:
            weights = tuple(Fraction(w) for w in weights)
            if len(weights) != horizon or any(w < 0 for w in weights):
                raise ValueError("round_weights must match horizon and be nonnegative")
            if not any(w > 0 for w in weights):
                raise ValueError("at least one round weight must be positive")
        object.__setattr__(self, "round_weights", weights)
        object.__setattr__(self, "initial_reconstruction", r0)
        object.__setattr__(self, "initial_reference", y0)

    @property
    def horizon(self) -> int:
        return len(self.sequences[0].updates)

    @property
    def initial_error(self) -> Vector:
        return vector_add(self.initial_reconstruction, self.initial_reference, -1)

    def round_weight(self, round_index: int) -> Fraction:
        if self.round_weights is None:
            return Fraction(1, 1)
        return self.round_weights[round_index]

    def fingerprint(self) -> str:
        return sha256_hex(self)


@dataclass(frozen=True)
class RoundOutcome:
    round: int  # 1-based
    update: Vector
    codeword: Codeword
    reconstruction: Vector
    reference: Vector
    error: Vector
    deviation2: Fraction
    bound2: Fraction
    feasible: bool

    def as_dict(self) -> dict[str, Any]:
        return {
            "round": self.round,
            "update": self.update,
            "code_id": self.codeword.code_id,
            "code_coefficients": self.codeword.coefficients,
            "physical_code": self.codeword.vector,
            "reconstruction": self.reconstruction,
            "reference": self.reference,
            "error": self.error,
            "deviation2": self.deviation2,
            "bound2": self.bound2,
            "feasible": self.feasible,
        }
