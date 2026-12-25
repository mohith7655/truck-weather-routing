"""What a trip and a route look like in this app, whichever service the route came from."""

from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field
from datetime import datetime
from itertools import accumulate, pairwise

from .geometry import miles_between

# A common US semi-truck: 72 feet long, 8.5 feet wide, 13.5 feet high, with 5 axles.
TRUCK = {"length": 21.9, "width": 2.6, "height": 4.11}  # meters
TRUCK_AXLES = 5
EMPTY_TRUCK_LB = 35_000
LEGAL_LIMIT_LB = 80_000
KG_PER_LB = 0.45359237


@dataclass(frozen=True)
class Trip:
    origin: tuple  # (latitude, longitude)
    destination: tuple
    departure: datetime  # with a time zone
    load_lb: float

    @property
    def straight_miles(self):
        return miles_between(self.origin, self.destination)

    @property
    def truck_kg(self):
        """The weight of the truck with its load, up to the usual US limit of 80,000 lb."""
        return round(min(EMPTY_TRUCK_LB + self.load_lb, LEGAL_LIMIT_LB) * KG_PER_LB)


@dataclass
class Route:
    line: list  # the road as (latitude, longitude) points
    miles: list  # the distance from the start at each point
    seconds: list  # the driving time from the start at each point
    roads: list = field(default_factory=list)  # the longest ones, such as ["I-35", "I-70"]

    def at_mile(self, mile):
        """The position and the driving time at a distance from the start."""
        after = min(bisect_right(self.miles, mile), len(self.miles) - 1)
        before = after - 1
        gap = self.miles[after] - self.miles[before]
        part = (mile - self.miles[before]) / gap if gap else 0

        def between(a, b):
            return a + (b - a) * part

        (lat1, lon1), (lat2, lon2) = self.line[before], self.line[after]
        position = (between(lat1, lat2), between(lon1, lon2))
        return position, between(self.seconds[before], self.seconds[after])

    def piece(self, start, end):
        """The part of the line between two distances from the start."""
        inside = self.line[bisect_right(self.miles, start) : bisect_left(self.miles, end)]
        return [self.at_mile(start)[0], *inside, self.at_mile(end)[0]]


def build_route(line, marks):
    """
    Give every point of a road its distance and driving time from the start.

    Routing services only give both at some points. Each of those is a mark here:
    (point number, miles, seconds). Between two marks, time grows evenly with distance.
    """
    miles, seconds = [0.0], [0.0]
    for (first, miles_a, seconds_a), (last, miles_b, seconds_b) in pairwise(marks):
        steps = [miles_between(a, b) for a, b in pairwise(line[first : last + 1])]
        total = sum(steps)
        for done in accumulate(steps):
            part = done / total if total else 1
            miles.append(miles_a + (miles_b - miles_a) * part)
            seconds.append(seconds_a + (seconds_b - seconds_a) * part)
    return Route(line, miles, seconds)


def longest_roads(stretches, count=3):
    """Pick the longest roads from (name, miles) pairs and list them in driving order."""
    totals = {}
    for name, miles in stretches:
        totals[name] = totals.get(name, 0) + miles
    longest = sorted(totals, key=totals.get, reverse=True)[:count]
    return [name for name in totals if name in longest]
