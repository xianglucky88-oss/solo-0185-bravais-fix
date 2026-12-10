"""Unimodular basis maps using a fraction-free determinant."""
from .coordinates import combine


def determinant(columns):
    matrix = [list(row) for row in zip(*columns, strict=True)]
    n = len(matrix)
    if not n or any(len(row) != n for row in matrix):
        raise ValueError('determinant requires square input')
    previous, sign = 1, 1
    for k in range(n - 1):
        pivot = next((row for row in range(k, n) if matrix[row][k]), None)
        if pivot is None:
            return 0
        if pivot != k:
            matrix[k], matrix[pivot] = matrix[pivot], matrix[k]
            sign = -sign
        current = matrix[k][k]
        for i in range(k + 1, n):
            for j in range(k + 1, n):
                matrix[i][j] = (current * matrix[i][j] - matrix[i][k] * matrix[k][j]) // previous
            matrix[i][k] = 0
        previous = current
    return sign * matrix[-1][-1]


def equivalent(original, reduced, transform):
    if original.rank != reduced.rank or len(transform) != original.rank:
        return False
    return (abs(determinant(transform)) == 1 and
            tuple(combine(original.columns, column) for column in transform) == reduced.columns)
