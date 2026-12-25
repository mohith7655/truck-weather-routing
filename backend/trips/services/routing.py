"""
Finds three truck routes that are really different from each other.

The routing service suggests a few routes, but some can be near copies and sometimes there
is only one. Copies are dropped. If that leaves fewer than three, the app asks for routes
through points beside the middle of the trip.
"""

from concurrent.futures import ThreadPoolExecutor
from itertools import batched, chain
from math import ceil, cos, floor, radians

from django.conf import settings
from rest_framework.exceptions import ValidationError

from . import tomtom, valhalla
from .checkpoints import is_abroad

WANTED_ROUTES = 3
SAME_ROAD = 0.8  # routes that share this much of their road count as the same route
MAX_DETOUR = 2.5  # skip a route that takes this many times as long as the fastest
# How far to step sideways from the middle, as a part of the trip's length.
SIDE_STEPS = (0.2, -0.2, 0.35, -0.35, 0.5, -0.5)

SQUARE_DEGREES = 0.01  # about 0.7 miles
STEP_MILES = 0.25


def routing_service():
    """Use TomTom when there is a key. Without one, use the free service."""
    return tomtom if settings.TOMTOM_API_KEY else valhalla


def find_routes(trip):
    """Return up to three different routes, starting with the service's favorite."""
    service = routing_service()
    found = service.fetch_routes(trip)
    routes = []
    # A truck needs permits for Canada and Mexico. Only a trip to Alaska has no other way.
    for route in [route for route in found if not goes_abroad(route)] or found:
        if is_different(route, routes):
            routes.append(route)
    if not routes:
        text = "No truck route was found. The roads there may not allow a truck that is 72 ft long."
        raise ValidationError({"detail": text})

    # Ask for two points at the same time, if the service allows that.
    for points in batched(via_points(trip, routes[0]), service.QUESTIONS_AT_ONCE):
        if len(routes) >= WANTED_ROUTES:
            break
        with ThreadPoolExecutor() as pool:
            answers = list(pool.map(lambda via: service.fetch_routes(trip, via), points))
        for route in chain.from_iterable(answers):
            if is_sensible(route, routes[0]) and is_different(route, routes):
                routes.append(route)
    return routes[:WANTED_ROUTES]


def via_points(trip, fastest):
    """Points beside the middle of the fastest route, on one side and then the other."""
    (lat, lon), _ = fastest.at_mile(fastest.miles[-1] / 2)
    squeeze = cos(radians(lat))  # a degree of longitude is shorter than one of latitude
    north = trip.destination[0] - trip.origin[0]
    east = (trip.destination[1] - trip.origin[1]) * squeeze
    for step in SIDE_STEPS:
        point = lat + east * step, lon - north * step / squeeze
        if not is_abroad(point):
            yield point


def is_different(route, others):
    """
    True when a route shares less than 80% of its road with every other route.

    Lay a grid of small squares over the map and compare the squares each route passes
    through. Dividing by the shorter route also catches a copy with an extra loop.
    """
    mine = {square for _, square in _walk(route)}
    for other in others:
        theirs = {square for _, square in _walk(other)}
        if len(mine & theirs) / min(len(mine), len(theirs)) >= SAME_ROAD:
            return False
    return True


def goes_abroad(route):
    """True when a route goes through Canada or Mexico. Looks at one point every 10 miles."""
    return any(is_abroad(route.at_mile(mile)[0]) for mile in range(0, int(route.miles[-1]), 10))


def is_sensible(route, fastest):
    """False for a route that is very slow, goes abroad, or drives back down the same road."""
    if route.seconds[-1] > fastest.seconds[-1] * MAX_DETOUR or goes_abroad(route):
        return False
    first_visit = {}
    steps = repeats = 0
    for mile, square in _walk(route):
        steps += 1
        if mile - first_visit.setdefault(square, mile) > 2:
            repeats += 1
    return repeats / steps < 0.03


def _walk(route):
    """Go along a route in quarter-mile steps, giving the distance and the map square."""
    length = route.miles[-1]
    for step in range(ceil(length / STEP_MILES) + 1):
        mile = min(step * STEP_MILES, length)
        (lat, lon), _ = route.at_mile(mile)
        yield mile, (floor(lat / SQUARE_DEGREES), floor(lon / SQUARE_DEGREES))
