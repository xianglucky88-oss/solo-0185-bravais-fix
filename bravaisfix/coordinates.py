"""Evaluate lattice points and preserve original-coordinate identities."""
def combine(columns, coefficients):
    pairs = tuple(zip(columns, coefficients, strict=True))
    return tuple(sum(coefficient * column[i] for column, coefficient in pairs)
                 for i in range(len(columns[0])))


def identity(size):
    return tuple(tuple(int(i == j) for i in range(size)) for j in range(size))
