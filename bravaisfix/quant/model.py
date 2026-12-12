"""Fixed per-codeword rational scoring model with an accept threshold."""
from dataclasses import dataclass
from fractions import Fraction

from .cells import normalize_codeword


@dataclass(frozen=True)
class FixedModel:
    """Assigns each physical codeword a fixed rational score.

    A codeword is judged positive iff ``score >= threshold``.  Scores are keyed
    by physical codeword (ambient tuple), so they are independent of the lattice
    basis used to find the codeword.
    """

    scores: dict
    threshold: Fraction

    def __post_init__(self):
        scores = {normalize_codeword(codeword): Fraction(score)
                  for codeword, score in self.scores.items()}
        if not scores:
            raise ValueError('the model needs at least one codeword score')
        object.__setattr__(self, 'scores', scores)
        object.__setattr__(self, 'threshold', Fraction(self.threshold))

    def score(self, codeword):
        try:
            return self.scores[codeword]
        except KeyError as exc:
            raise KeyError(f'no fixed score for codeword {codeword}') from exc

    def predict(self, codeword):
        return 1 if self.score(codeword) >= self.threshold else 0
