"""
Finds three truck routes that are really different from each other.

The routing service suggests a few routes, but some can be near copies and sometimes there
is only one. Copies are dropped. If that leaves fewer than three, the app asks for routes
through points beside the middle of the trip.
"""

from math import ceil, cos, floor, radians

from django.conf import settings
from rest_framework.exceptions import ValidationError

from . import tomtom, valhalla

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
    routes = []
    for route in service.fetch_routes(trip):
        if is_different(route, routes):
            routes.append(route)
    if not routes:
        raise ValidationError({"detail": "No truck route was found between these places."})

    for via in via_points(trip, routes[0]):
        if len(routes) >= WANTED_ROUTES:
            break
        for route in service.fetch_routes(trip, via):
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
        yield lat + east * step, lon - north * step / squeeze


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


def is_sensible(route, fastest):
    """False for a very slow route, or one that drives up a road and back down it."""
    if route.seconds[-1] > fastest.seconds[-1] * MAX_DETOUR:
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
