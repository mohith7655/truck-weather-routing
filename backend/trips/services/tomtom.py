"""
Truck routes from TomTom, which also knows about traffic and has no distance limit.

It needs a free key. TomTom's terms don't allow storing its routes on a server, so they are
never cached here.
"""

import re
from datetime import UTC, datetime, timedelta
from time import sleep

from django.conf import settings

from .http_client import RequestRefused, TooManyRequests, get_json
from .route import TRUCK, TRUCK_AXLES, build_route, longest_roads

URL = "https://api.tomtom.com/routing/1/calculateRoute/{stops}/json"
CREDIT = "Routes © TomTom"
METERS_PER_MILE = 1609.344
MAX_CIRCLE_METERS = 135_000
ALTERNATIVES = 2  # besides the best route. Each one costs TomTom extra time.
LONG_TRIP_MILES = 800  # in a straight line
TIME_LIMIT_SECONDS = 35  # TomTom itself gives up after about 30
TOP_SPEED_KMH = 105  # 65 mph. Otherwise, TomTom's trucks drive almost 80 mph on some highways.
QUESTIONS_AT_ONCE = 2  # it allows 5 a second
NO_ROUTE = ("NO_ROUTE_FOUND", "MAP_MATCHING_FAILURE")


def fetch_routes(trip, via=None):
    """Get truck routes, best first. A via point gives one route that passes near it."""
    stops = ["{},{}".format(*trip.origin), "{},{}".format(*trip.destination)]
    if via:
        # TomTom picks the best road through this circle, instead of visiting an exact spot.
        radius = min(round(trip.straight_miles * 0.1 * METERS_PER_MILE), MAX_CIRCLE_METERS)
        stops.insert(1, f"circle({via[0]:.5f},{via[1]:.5f},{radius})")

    # Looking for alternatives takes much longer on a long trip. The app then asks for the
    # best route only, and finds the others faster through via points.
    only_one = via or trip.straight_miles > LONG_TRIP_MILES
    soon = datetime.now(UTC) + timedelta(minutes=1)  # TomTom refuses times in the past
    params = {
        "key": settings.TOMTOM_API_KEY,
        "travelMode": "truck",
        "vehicleCommercial": "true",
        "vehicleWeight": trip.truck_kg,
        "vehicleLength": TRUCK["length"],
        "vehicleWidth": TRUCK["width"],
        "vehicleHeight": TRUCK["height"],
        "vehicleNumberOfAxles": TRUCK_AXLES,
        "vehicleMaxSpeed": TOP_SPEED_KMH,
        "avoid": "borderCrossings",  # only a trip to Alaska has no other way
        "departAt": max(trip.departure, soon).isoformat(timespec="seconds"),
        "maxAlternatives": 0 if only_one else ALTERNATIVES,
        "extendedRouteRepresentation": ["distance", "travelTime"],
        "sectionType": "importantRoadStretch",
    }
    try:
        answer = _ask(URL.format(stops=":".join(stops)), params)
    except RequestRefused as refusal:
        if refusal.answer.get("detailedError", {}).get("code") in NO_ROUTE:
            return []
        raise
    return [_read_route(found) for found in answer["routes"]]


def _ask(address, params):
    """TomTom allows 5 questions a second. After one too many, a short break is enough."""
    try:
        return get_json("Route planning", address, params, TIME_LIMIT_SECONDS)
    except TooManyRequests:
        sleep(1)
        return get_json("Route planning", address, params, TIME_LIMIT_SECONDS)


def _read_route(found):
    """TomTom gives the distance and time at chosen points of the line, called progress."""
    line = [(p["latitude"], p["longitude"]) for leg in found["legs"] for p in leg["points"]]
    marks = [
        (p["pointIndex"], p["distanceInMeters"] / METERS_PER_MILE, p["travelTimeInSeconds"])
        for p in found["progress"]
    ]
    route = build_route(line, marks)
    stretches = []
    for section in found.get("sections", []):
        if section["sectionType"] == "IMPORTANT_ROAD_STRETCH":
            start, end = section["startPointIndex"], section["endPointIndex"]
            stretches.append((_road_name(section), route.miles[end] - route.miles[start]))
    route.roads = longest_roads(stretches)
    return route


def _road_name(section):
    """The road number as "I-35" when there is one, or else the name of the street."""
    numbers = section.get("roadNumbers")
    if not numbers:
        return section["streetName"]["text"]
    match = re.match(r"([A-Z]{1,2})[ -]?(\d+)", numbers[0]["text"])
    return "-".join(match.groups()) if match else numbers[0]["text"]
