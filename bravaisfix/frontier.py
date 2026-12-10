"""Stable nearest-first iterator over a possibly large closed integer interval."""
from .numbers import nearest_integer


def closest_first(interval, center):
    right = min(interval.stop, max(interval.start, nearest_integer(center)))
    left = right - 1
    while left >= interval.start or right < interval.stop:
        if right >= interval.stop or (left >= interval.start and center - left <= right - center):
            yield left
            left -= 1
        else:
            yield right
            right += 1
