"""Conditional coordinate centers given a fixed higher-coordinate suffix."""
def center(gs, projection, suffix, level):
    return projection.centers[level] - sum(gs.mu[j][level] * suffix[j]
                                          for j in range(level + 1, len(suffix)))
