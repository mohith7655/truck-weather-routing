"""Distances and shapes on the map. A point is always (latitude, longitude)."""

from math import asin, cos, hypot, radians, sin, sqrt

EARTH_RADIUS_MILES = 3958.8


def miles_between(a, b):
    """The straight distance in miles between two points (the haversine formula)."""
    lat1, lon1, lat2, lon2 = map(radians, (*a, *b))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * asin(sqrt(h))


def simplify(line, tolerance=0.0004):
    """
    Drop points that barely change the shape of a line, so the browser gets less data.

    This is the Douglas-Peucker method. Find the point furthest from the straight line
    between both ends. If it is close enough, the straight line will do. If not, keep that
    point and do the same on both sides of it. The tolerance is in degrees (about 40 m).
    """
    if len(line) < 3:
        return line
    distances = [_distance_to_segment(point, line[0], line[-1]) for point in line]
    furthest = max(range(len(line)), key=distances.__getitem__)
    if distances[furthest] <= tolerance:
        return [line[0], line[-1]]
    return simplify(line[: furthest + 1], tolerance)[:-1] + simplify(line[furthest:], tolerance)


def _distance_to_segment(point, start, end):
    """The distance in degrees from a point to the straight line between two others."""
    y, x = end[0] - start[0], end[1] - start[1]
    length_squared = x * x + y * y
    if length_squared == 0:
        return hypot(point[0] - start[0], point[1] - start[1])
    along = ((point[0] - start[0]) * y + (point[1] - start[1]) * x) / length_squared
    along = min(1, max(0, along))
    return hypot(point[0] - (start[0] + along * y), point[1] - (start[1] + along * x))
