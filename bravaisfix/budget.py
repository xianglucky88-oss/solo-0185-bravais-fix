"""Count branches even when a partial suffix cannot reach a leaf."""
from dataclasses import dataclass


@dataclass
class Budget:
    limit: int
    visited: int = 0

    def __post_init__(self):
        if type(self.limit) is not int or self.limit < 0:
            raise ValueError('node budget must be a nonnegative integer')

    def enter(self):
        if self.visited == self.limit:
            return False
        self.visited += 1
        return True
