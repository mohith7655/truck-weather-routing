import json
from datetime import UTC, datetime
from threading import Barrier
from unittest.mock import Mock, patch

import requests
from django.test import SimpleTestCase, override_settings
from rest_framework.exceptions import ValidationError

from trips.services import routing, tomtom, valhalla
from trips.services.checkpoints import is_abroad
from trips.services.geometry import miles_between, simplify
from trips.services.http_client import ServiceUnavailable, get_json
from trips.services.route import Trip, build_route, longest_roads

GET = "trips.services.http_client.session.get"
WEST, EAST = (35.0, -101.0), (35.0, -99.0)  # 113 miles apart
TRIP = Trip(WEST, EAST, datetime(2030, 1, 1, 12, tzinfo=UTC), load_lb=30_000)


def road(*points, hours=2):
    """A route that goes straight from point to point, at an even speed."""
    line = [points[0]]
    for a, b in zip(points, points[1:], strict=False):
        line += [(a[0] + (b[0] - a[0]) * n / 50, a[1] + (b[1] - a[1]) * n / 50) for n in range(1, 51)]
    miles = sum(miles_between(a, b) for a, b in zip(line, line[1:], strict=False))
    return build_route(line, [(0, 0, 0), (len(line) - 1, miles, hours * 3600)])


STRAIGHT = road(WEST, EAST)
NORTH = road(WEST, (35.5, -100), EAST)
SOUTH = road(WEST, (34.5, -100), EAST)

DETROIT, BUFFALO = (42.33, -83.05), (42.89, -78.88)
THROUGH_CANADA = road(DETROIT, BUFFALO)
THROUGH_OHIO = road(DETROIT, (41.6, -83.6), (41.1, -81.6), (42.0, -80.0), (42.4, -79.2), BUFFALO)


class GeometryTests(SimpleTestCase):
    def test_distance_between_two_cities(self):
        dallas, denver = (32.7767, -96.797), (39.7392, -104.9903)
        self.assertAlmostEqual(miles_between(dallas, denver), 663, delta=1)

    def test_simplify_keeps_corners_and_drops_points_on_a_straight_line(self):
        corner = (35.5, -100)
        self.assertEqual(simplify(NORTH.line), [WEST, corner, EAST])


class RouteTests(SimpleTestCase):
    def test_distance_and_time_grow_evenly_between_marks(self):
        points = [(35, -100), (35, -99), (35, -98), (35, -97)]
        route = build_route(points, [(0, 0, 0), (2, 100, 3600), (3, 160, 9000)])
        self.assertEqual([round(mile) for mile in route.miles], [0, 50, 100, 160])
        self.assertEqual([round(second) for second in route.seconds], [0, 1800, 3600, 9000])
        position, seconds = route.at_mile(25)
        self.assertAlmostEqual(position[1], -99.5, places=3)
        self.assertAlmostEqual(seconds, 900, places=3)

    def test_the_longest_roads_are_listed_in_driving_order(self):
        stretches = [("US-81", 20), ("I-35", 200), ("TX-9", 2), ("I-70", 400), ("I-35", 10)]
        self.assertEqual(longest_roads(stretches, count=2), ["I-35", "I-70"])

    def test_the_truck_weight_stops_at_the_legal_limit(self):
        self.assertEqual(TRIP.truck_kg, 29_484)  # 35,000 + 30,000 lb
        heavy = Trip(WEST, EAST, TRIP.departure, load_lb=70_000)
        self.assertEqual(heavy.truck_kg, 36_287)  # 80,000 lb


class DifferentRoutesTests(SimpleTestCase):
    """The routing service is replaced by a list of ready answers."""

    def find(self, *answers):
        self.service = Mock(QUESTIONS_AT_ONCE=1)
        self.service.fetch_routes.side_effect = [*answers, *[[]] * 10]
        with patch.object(routing, "routing_service", return_value=self.service):
            return routing.find_routes(TRIP)

    def test_three_different_routes_need_one_question(self):
        self.assertEqual(self.find([STRAIGHT, NORTH, SOUTH]), [STRAIGHT, NORTH, SOUTH])
        self.assertEqual(self.service.fetch_routes.call_count, 1)

    def test_a_copy_is_dropped_and_a_via_point_fills_the_gap(self):
        copy = road(WEST, (35.001, -100), EAST)
        self.assertEqual(self.find([STRAIGHT, copy, NORTH], [SOUTH]), [STRAIGHT, NORTH, SOUTH])

    def test_a_copy_with_an_extra_loop_is_still_a_copy(self):
        loop = road(WEST, (35, -100.5), (35.6, -100.5), (35.6, -100.4), (35, -100.4), EAST)
        self.assertFalse(routing.is_different(loop, [STRAIGHT]))

    def test_a_route_that_shares_half_its_road_is_different(self):
        half = road(WEST, (35, -100), (35.4, -99.5), EAST)
        self.assertTrue(routing.is_different(half, [STRAIGHT]))

    def test_a_route_that_drives_back_down_the_same_road_is_skipped(self):
        there_and_back = road(WEST, (35.4, -100.5), (36, -100.2), (35.4, -100.5), (35.4, -99.5), EAST)
        self.assertFalse(routing.is_sensible(there_and_back, STRAIGHT))
        self.assertEqual(self.find([STRAIGHT], [there_and_back], [NORTH]), [STRAIGHT, NORTH])

    def test_a_far_too_slow_route_is_skipped(self):
        slow = road(WEST, (35.5, -100), EAST, hours=5.1)
        self.assertEqual(self.find([STRAIGHT], [slow]), [STRAIGHT])

    def test_a_via_point_that_leads_back_to_the_same_road_is_skipped(self):
        self.assertEqual(self.find([STRAIGHT], [STRAIGHT], [NORTH]), [STRAIGHT, NORTH])

    def test_both_sides_are_asked_for_at_the_same_time(self):
        both_waiting = Barrier(2, timeout=5)  # opens only when two questions wait together

        def answer(trip, via=None):
            if via is None:
                return [STRAIGHT]
            both_waiting.wait()
            return [NORTH if via[0] > 35 else SOUTH]

        service = Mock(QUESTIONS_AT_ONCE=2, fetch_routes=Mock(side_effect=answer))
        with patch.object(routing, "routing_service", return_value=service):
            self.assertEqual(routing.find_routes(TRIP), [STRAIGHT, NORTH, SOUTH])
        self.assertEqual(service.fetch_routes.call_count, 3)

    def test_a_route_through_canada_is_dropped(self):
        self.assertEqual(self.find([THROUGH_CANADA, THROUGH_OHIO]), [THROUGH_OHIO])
        self.assertEqual(self.find([THROUGH_OHIO], [THROUGH_CANADA]), [THROUGH_OHIO])

    def test_a_route_through_canada_is_kept_when_there_is_no_other(self):
        self.assertEqual(self.find([THROUGH_CANADA]), [THROUGH_CANADA])

    def test_never_more_than_three(self):
        extra = road(WEST, (36.5, -100), EAST)
        self.assertEqual(len(self.find([STRAIGHT, NORTH, SOUTH, extra])), 3)

    def test_no_route_at_all_is_an_error(self):
        with self.assertRaisesMessage(ValidationError, "No truck route was found"):
            self.find([])

    def test_via_points_lie_on_both_sides_of_the_middle(self):
        points = list(routing.via_points(TRIP, STRAIGHT))
        self.assertAlmostEqual(points[0][1], -100, places=3)
        self.assertGreater(points[0][0], 35.2)
        self.assertLess(points[1][0], 34.8)

    def test_via_points_in_canada_are_left_out(self):
        trip = Trip(DETROIT, BUFFALO, TRIP.departure, load_lb=30_000)
        points = list(routing.via_points(trip, THROUGH_OHIO))
        self.assertFalse(any(is_abroad(point) for point in points))
        self.assertGreaterEqual(len(points), 3)  # the side with Ohio stays
        self.assertLess(len(points), len(routing.SIDE_STEPS))

    def test_tomtom_is_used_only_when_there_is_a_key(self):
        with override_settings(TOMTOM_API_KEY="test-key"):
            self.assertIs(routing.routing_service(), tomtom)
        with override_settings(TOMTOM_API_KEY=""):
            self.assertIs(routing.routing_service(), valhalla)


class ServiceTests(SimpleTestCase):
    """Both services must turn their own kind of answer into the same kind of route."""

    def setUp(self):
        valhalla._ask.cache_clear()
        patcher = patch(GET)
        self.get = patcher.start()
        self.addCleanup(patcher.stop)
        no_waiting = patch.object(valhalla, "SECONDS_PER_REQUEST", 0)
        no_waiting.start()
        self.addCleanup(no_waiting.stop)

    def answers(self, status, body):
        self.get.return_value = Mock(status_code=status, json=lambda: body)

    VALHALLA_LEG = {
        # (35, -100), (35, -99), (35, -98) in Valhalla's compressed form
        "shape": "_kfwaA~nov}D?_c`|@?_c`|@",
        "maneuvers": [
            {"end_shape_index": 1, "length": 60, "time": 3600, "street_names": ["I 35E North"]},
            {"end_shape_index": 2, "length": 50, "time": 3000, "street_names": ["Main Street"]},
            {"end_shape_index": 2, "length": 0, "time": 0},
        ],
    }

    def test_valhalla(self):
        trip = {"trip": {"legs": [self.VALHALLA_LEG]}}
        self.answers(200, {**trip, "alternates": [trip]})
        first, second = valhalla.fetch_routes(TRIP)
        self.assertEqual(first.line, [(35, -100), (35, -99), (35, -98)])
        self.assertEqual(first.miles, [0, 60, 110])
        self.assertEqual(first.seconds, [0, 3600, 6600])
        self.assertEqual(first.roads, ["I-35"])
        self.assertEqual(second.miles, first.miles)

    def test_valhalla_remembers_an_answer(self):
        self.answers(200, {"trip": {"legs": [self.VALHALLA_LEG]}})
        valhalla.fetch_routes(TRIP)
        valhalla.fetch_routes(TRIP)
        self.assertEqual(self.get.call_count, 1)

    def test_valhalla_is_asked_to_stay_in_the_us(self):
        self.answers(200, {"trip": {"legs": [self.VALHALLA_LEG]}})
        valhalla.fetch_routes(TRIP)
        question = json.loads(self.get.call_args.kwargs["params"]["json"])
        truck = question["costing_options"]["truck"]
        self.assertEqual(truck["country_crossing_penalty"], 43_200)

    def test_valhalla_says_when_a_trip_is_too_long(self):
        self.answers(400, {"error_code": 154})
        with self.assertRaisesMessage(ValidationError, "too long"):
            valhalla.fetch_routes(TRIP)
        # When only the detour through a via point is too long, the trip itself is fine.
        self.assertEqual(valhalla.fetch_routes(TRIP, via=(35.5, -100)), [])

    def test_valhalla_no_route_is_not_an_error_but_a_bad_request_is(self):
        self.answers(400, {"error_code": 442})
        self.assertEqual(valhalla.fetch_routes(TRIP), [])
        self.answers(400, {"error_code": 100})
        with self.assertRaises(ServiceUnavailable):
            valhalla.fetch_routes(TRIP, via=(35.5, -100))

    TOMTOM_ANSWER = {
        "routes": [
            {
                "legs": [
                    {
                        "points": [
                            {"latitude": 35, "longitude": -100},
                            {"latitude": 35, "longitude": -99},
                            {"latitude": 35, "longitude": -98},
                        ]
                    }
                ],
                "progress": [
                    {"pointIndex": 0, "distanceInMeters": 0, "travelTimeInSeconds": 0},
                    {"pointIndex": 2, "distanceInMeters": 160_934.4, "travelTimeInSeconds": 7200},
                ],
                "sections": [
                    {
                        "startPointIndex": 0,
                        "endPointIndex": 1,
                        "sectionType": "IMPORTANT_ROAD_STRETCH",
                        "roadNumbers": [{"text": "I-35E"}],
                    },
                    {
                        "startPointIndex": 1,
                        "endPointIndex": 2,
                        "sectionType": "IMPORTANT_ROAD_STRETCH",
                        "streetName": {"text": "Loop Road"},
                    },
                ],
            }
        ]
    }

    @override_settings(TOMTOM_API_KEY="test-key")
    def test_tomtom(self):
        self.answers(200, self.TOMTOM_ANSWER)
        (route,) = tomtom.fetch_routes(TRIP)
        self.assertEqual([round(mile, 3) for mile in route.miles], [0, 50, 100])
        self.assertEqual([round(second) for second in route.seconds], [0, 3600, 7200])
        self.assertEqual(route.roads, ["I-35", "Loop Road"])

        params = self.get.call_args.kwargs["params"]
        self.assertEqual(params["key"], "test-key")
        self.assertEqual(params["travelMode"], "truck")
        self.assertEqual(params["departAt"], "2030-01-01T12:00:00+00:00")
        self.assertEqual(params["avoid"], "borderCrossings")
        self.assertEqual(params["vehicleMaxSpeed"], 105)  # 65 mph
        self.assertGreater(self.get.call_args.kwargs["timeout"], 30)

    @override_settings(TOMTOM_API_KEY="test-key")
    def test_tomtom_looks_for_alternatives_only_on_shorter_trips(self):
        self.answers(200, self.TOMTOM_ANSWER)
        los_angeles, new_york = (34.05, -118.24), (40.71, -74.01)
        coast_to_coast = Trip(los_angeles, new_york, TRIP.departure, load_lb=30_000)
        cases = [(TRIP, None, 2), (TRIP, (35.5, -100), 0), (coast_to_coast, None, 0)]
        for trip, via, alternatives in cases:
            with self.subTest(trip=trip, via=via):
                tomtom.fetch_routes(trip, via)
                params = self.get.call_args.kwargs["params"]
                self.assertEqual(params["maxAlternatives"], alternatives)

    @override_settings(TOMTOM_API_KEY="test-key")
    @patch.object(tomtom, "sleep")
    def test_tomtom_is_asked_again_after_too_many_questions(self, sleep):
        busy = Mock(status_code=429, text="")
        fine = Mock(status_code=200, json=lambda: self.TOMTOM_ANSWER)
        with self.assertLogs("trips"):
            self.get.side_effect = [busy, fine]
            self.assertEqual(len(tomtom.fetch_routes(TRIP)), 1)
            sleep.assert_called_once_with(1)
            self.get.side_effect = [busy, busy]
            with self.assertRaisesMessage(ServiceUnavailable, "has reached its limit"):
                tomtom.fetch_routes(TRIP)

    @override_settings(TOMTOM_API_KEY="test-key")
    def test_tomtom_goes_through_a_circle_around_a_via_point(self):
        self.answers(200, self.TOMTOM_ANSWER)
        tomtom.fetch_routes(TRIP, via=(35.5, -100))
        url = self.get.call_args.args[0]
        self.assertIn("/35.0,-101.0:circle(35.50000,-100.00000,18", url)

    @override_settings(TOMTOM_API_KEY="test-key")
    def test_tomtom_no_route_is_not_an_error_but_a_bad_request_is(self):
        self.answers(400, {"detailedError": {"code": "NO_ROUTE_FOUND"}})
        self.assertEqual(tomtom.fetch_routes(TRIP), [])
        self.answers(400, {"detailedError": {"code": "BAD_INPUT"}})
        with self.assertRaises(ServiceUnavailable):
            tomtom.fetch_routes(TRIP)

    def test_a_key_never_reaches_the_log(self):
        self.get.side_effect = requests.ConnectionError("failed: https://x.test/?key=secret-key")
        with self.assertLogs("trips.services.http_client", "WARNING") as log:
            with self.assertRaises(ServiceUnavailable):
                get_json("Route planning", "https://x.test/", {"key": "secret-key"})
        self.assertNotIn("secret-key", "".join(log.output))

    def test_a_reached_limit_says_when_to_try_again(self):
        cases = {
            "Daily API request limit exceeded. Please try again tomorrow.": "tomorrow",
            "Hourly API request limit exceeded. Please try again in the next hour.": "in an hour",
            "Minutely API request limit exceeded. Please try again in one minute.": "in a minute",
            "": "in a minute",
        }
        for reason, when in cases.items():
            self.get.return_value = Mock(status_code=429, text=reason)
            message = f"The weather service has reached its limit. Please try again {when}."
            with self.subTest(reason=reason), self.assertLogs("trips"):
                with self.assertRaisesMessage(ServiceUnavailable, message):
                    get_json("The weather service", "https://x.test/", {})
