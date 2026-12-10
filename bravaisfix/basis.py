"""Immutable integer columns, with dimensions bounded for exact search."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Basis:
    columns: tuple

    def __post_init__(self):
        columns = tuple(tuple(column) for column in self.columns)
        if not 1 <= len(columns) <= 24 or not len(columns) <= len(columns[0]) <= 256:
            raise ValueError('invalid basis dimensions')
        if any(len(column) != len(columns[0]) for column in columns):
            raise ValueError('irregular basis')
        if any(type(value) is not int for column in columns for value in column):
            raise TypeError('basis coordinates must be integers')
        object.__setattr__(self, 'columns', columns)

    @property
    def rank(self):
        return len(self.columns)

    @property
    def ambient(self):
        return len(self.columns[0])
