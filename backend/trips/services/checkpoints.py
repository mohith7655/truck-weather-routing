"""Places checkpoints along a route and works out when the truck reaches each one."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from itertools import pairwise
from math import ceil
from zoneinfo import ZoneInfo

from tzfpy import get_tz

from .geometry import simplify
from .risk import RiskLevel

# Every US time zone that starts with America, such as America/Denver
US_TIME_ZONES = {
    *("New_York", "Detroit", "Indiana", "Kentucky", "Chicago", "Menominee", "North_Dakota"),
    *("Denver", "Boise", "Phoenix", "Los_Angeles"),
    *("Anchorage", "Juneau", "Sitka", "Metlakatla", "Yakutat", "Nome", "Adak"),
}


@dataclass
class Checkpoint:
    mile: float  # the distance from the start
    position: tuple  # (latitude, longitude)
    eta: datetime  # in the local time of this place
    miles_covered: float  # how much road this checkpoint speaks for
    line: list  # that part of the road, as points
    weather: dict | None = None  # None means there is no forecast
    risk: RiskLevel | None = None
    causes: dict | None = None  # the risk level from wind, rain, snow and load


def time_zone_at(position):
    """The time zone of a place, such as America/Denver."""
    lat, lon = position
    return ZoneInfo(get_tz(lon, lat))  # this library wants the longitude first


def is_abroad(position):
    """True in Canada and Mexico, because they have time zones of their own."""
    lat, lon = position
    names = get_tz(lon, lat).split("/")  # such as America, Indiana and Knox. The sea has Etc.
    return names[0] == "America" and US_TIME_ZONES.isdisjoint(names)


def departure_in_utc(origin, local_time):
    """The driver enters the local time at the origin. Everything after that uses UTC."""
    return local_time.replace(tzinfo=time_zone_at(origin)).astimezone(UTC)


def place_checkpoints(route, interval_miles, departure):
    """
    Put a checkpoint at the start, after every interval, and at the end.

    Each one speaks for the road halfway to its neighbors on both sides. Together they
    cover every mile of the route exactly once.
    """
    length = route.miles[-1]
    miles = [step * interval_miles for step in range(ceil(length / interval_miles))]
    miles.append(length)
    borders = [0, *((a + b) / 2 for a, b in pairwise(miles)), length]

    checkpoints = []
    for mile, (start, end) in zip(miles, pairwise(borders), strict=True):
        position, seconds = route.at_mile(mile)
        # Add the driving time in UTC. Local clocks can jump an hour during the trip, at a
        # time zone border or when daylight saving time starts or ends.
        eta = departure.astimezone(UTC) + timedelta(seconds=seconds)
        checkpoints.append(
            Checkpoint(
                mile=mile,
                position=position,
                eta=eta.astimezone(time_zone_at(position)),
                miles_covered=end - start,
                # Both halves are simplified on their own, so the checkpoint stays on the line.
                line=simplify(route.piece(start, mile)) + simplify(route.piece(mile, end))[1:],
            )
        )
    return checkpoints
