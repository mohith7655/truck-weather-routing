"""
Truck routes from Valhalla, a free routing service built on OpenStreetMap data.

It needs no key, so the app uses it when there is no TomTom key. Its public server is run
by volunteers. They ask for one request a second, and it refuses trips over 1,500 km.
"""

import json
import re
from functools import lru_cache
from itertools import accumulate
from threading import Lock
from time import monotonic, sleep

from django.conf import settings
from rest_framework.exceptions import ValidationError

from .http_client import RequestRefused, get_json
from .route import TRUCK, TRUCK_AXLES, build_route, longest_roads

CREDIT = "Routes by Valhalla"
SECONDS_PER_REQUEST = 1
QUESTIONS_AT_ONCE = 1
BORDER_PENALTY = 43_200  # the highest one there is, to keep trucks in the US
# Valhalla's own error numbers
TOO_LONG = 154
NO_ROUTE = (170, 171, 442)

_one_at_a_time = Lock()


def fetch_routes(trip, via=None):
    """Get truck routes, best first. A via point gives one route that passes near it."""
    stops = [trip.origin, trip.destination]
    locations = [{"lat": lat, "lon": lon} for lat, lon in stops]
    if via:
        # Use a bigger road near the via point, so the truck isn't sent down a farm track.
        road = "primary" if trip.straight_miles > 100 else "secondary"
        nearby = {"min_road_class": road, "exclude_ramp": True}
        point = {"lat": via[0], "lon": via[1], "type": "through"}
        locations.insert(1, {**point, "radius": 200, "search_filter": nearby})

    truck = {**TRUCK, "axle_count": TRUCK_AXLES, "weight": trip.truck_kg / 1000}
    truck["country_crossing_penalty"] = BORDER_PENALTY
    question = {
        "locations": locations,
        "costing": "truck",
        "costing_options": {"truck": truck},
        "alternates": 0 if via else 2,
        "units": "miles",
    }
    try:
        # The separators leave out spaces, which this server can't read in a web address.
        answer = _ask(json.dumps(question, separators=(",", ":")))
    except RequestRefused as refusal:
        reason = refusal.answer.get("error_code")
        if reason in NO_ROUTE or (via and reason == TOO_LONG):  # too long with this detour
            return []
        if reason == TOO_LONG:
            raise ValidationError(
                {
                    "detail": "This trip is too long for the free routing service. It can plan "
                    "up to 930 miles in a straight line. A TomTom key removes this limit."
                }
            ) from refusal
        raise
    trips = [answer["trip"], *(other["trip"] for other in answer.get("alternates", []))]
    return [_read_route(found["legs"][0]) for found in trips]


@lru_cache(maxsize=40)
def _ask(question):
    """Send one question at a time and at most one a second. Recent answers are remembered."""
    with _one_at_a_time:
        started = monotonic()
        try:
            return get_json("Route planning", settings.VALHALLA_URL, {"json": question})
        finally:
            sleep(max(0, SECONDS_PER_REQUEST - (monotonic() - started)))


def _read_route(leg):
    """Valhalla gives the distance and time of each step, such as "stay on I-35"."""
    steps = leg["maneuvers"]
    points = [step["end_shape_index"] for step in steps]
    miles = accumulate(step["length"] for step in steps)
    seconds = accumulate(step["time"] for step in steps)
    marks = [(0, 0, 0), *zip(points, miles, seconds, strict=True)]
    route = build_route(_decode_line(leg["shape"]), marks)
    route.roads = longest_roads(
        (road, step["length"]) for step in steps if (road := _road_number(step))
    )
    return route


def _road_number(step):
    """Turn the first name like "I 35E North" into "I-35". Other street names are skipped."""
    for name in step.get("street_names", []):
        if match := re.match(r"([A-Z]{1,2}) (\d+)", name):
            return "-".join(match.groups())
    return None


def _decode_line(text):
    """
    Turn Valhalla's compressed line into points.

    The format is Google's "encoded polyline": each number is the change since the last
    point, stored in groups of 5 bits, one letter for each group.
    """
    changes, number, shift = [], 0, 0
    for letter in text:
        value = ord(letter) - 63
        number |= (value & 0x1F) << shift
        shift += 5
        if value < 0x20:  # the last group of this number
            changes.append(~(number >> 1) if number & 1 else number >> 1)
            number = shift = 0
    lats, lons = accumulate(changes[::2]), accumulate(changes[1::2])
    return [(lat / 1e6, lon / 1e6) for lat, lon in zip(lats, lons, strict=True)]
