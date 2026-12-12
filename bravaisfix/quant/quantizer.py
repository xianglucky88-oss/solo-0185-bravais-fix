"""Online deterministic quantization: physical codeword, score and class."""
from dataclasses import dataclass
from fractions import Fraction

from .cells import QuantizerCells, normalize_codeword
from .model import FixedModel


@dataclass(frozen=True)
class Quantization:
    point: tuple
    codeword: tuple
    tied: frozenset
    score: object
    label: int
    distance2: object


@dataclass(frozen=True)
class Quantizer:
    """A quantizer bound to certified cells, an adjudication order and a model.

    It only quantizes to a nearest physical lattice point under the original
    metric; equidistant points are resolved by the fixed order.  Because all
    outputs are physical quantities, swapping to an equivalent lattice basis or
    re-sharding calibration cannot change them.
    """

    cells: QuantizerCells
    order: tuple
    model: FixedModel

    def __post_init__(self):
        order = tuple(normalize_codeword(codeword) for codeword in self.order)
        if frozenset(order) != self.cells.codewords or len(order) != len(set(order)):
            raise ValueError('order must permute every certified codeword')
        object.__setattr__(self, 'order', order)
        object.__setattr__(self, 'priority',
                           {codeword: rank for rank, codeword in enumerate(order)})

    def quantize(self, point):
        point = tuple(point)
        if len(point) != 2:
            raise ValueError('quantizer accepts two-dimensional points')
        point = tuple(Fraction(v) for v in point)
        if not (self.cells.lower[0] <= point[0] <= self.cells.upper[0]
                and self.cells.lower[1] <= point[1] <= self.cells.upper[1]):
            raise ValueError('point lies outside the deployment region')
        tied = self.cells.nearest_set(point)
        codeword = min(tied, key=lambda cw: self.priority[cw])
        score = self.model.score(codeword)
        return Quantization(
            point=point,
            codeword=codeword,
            tied=frozenset(tied),
            score=score,
            label=self.model.predict(codeword),
            distance2=self.cells.metric.dot(
                tuple(point[i] - codeword[i] for i in range(2)),
                tuple(point[i] - codeword[i] for i in range(2))),
        )
