"""A modular linear constraint in the original lattice coordinates."""
from dataclasses import dataclass
from .vector import dot


@dataclass(frozen=True)
class Congruence:
    weights: tuple
    modulus: int
    residue: int

    def __post_init__(self):
        weights = tuple(self.weights)
        if not weights or any(type(x) is not int for x in (*weights, self.modulus, self.residue)):
            raise ValueError('congruence needs integer coefficients')
        if self.modulus < 2:
            raise ValueError('modulus must be at least two')
        object.__setattr__(self, 'weights', weights)
        object.__setattr__(self, 'residue', self.residue % self.modulus)

    def accepts(self, coefficients):
        return dot(self.weights, coefficients) % self.modulus == self.residue
