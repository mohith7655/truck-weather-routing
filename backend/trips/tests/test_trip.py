from datetime import UTC, datetime, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.core.cache import cache
from django.test import SimpleTestCase

from trips.services.route import build_route

DALLAS, DENVER = (32.776, -96.797), (39.739, -104.985)
WEST, EAST = (36.0, -103.5), (36.0, -98.0)  # New Mexico and Oklahoma, on the way


def route(middle, hours):
    marks = [(0, 0, 0), (1, 400, hours * 1800), (2, 800, hours * 3600)]
    return build_route([DALLAS, middle, DENVER], marks)


class EndpointTests(SimpleTestCase):
    """Sends whole requests. Only the routing service and the weather service are replaced."""

    def setUp(self):
        cache.clear()
        self.routes = [route(WEST, hours=12), route(EAST, hours=13)]
        self.weather = lambda lat, lon: {}
        self.last_day = datetime.now(UTC).date() + timedelta(days=15)
        self.replace("trips.services.trip.find_routes", lambda trip: self.routes)
        self.replace("trips.services.weather._ask", self.answer)

    def replace(self, name, stand_in):
        patcher = patch(name, stand_in)
        patcher.start()
        self.addCleanup(patcher.stop)

    def answer(self, places, first_day, last_day):
        """A forecast with the same weather in every hour, chosen by self.weather."""
        hours = ((last_day - first_day).days + 1) * 24
        calm = {"wind_mph": 5, "gust_mph": 9, "rain_in_hr": 0, "snow_in_hr": 0}
        start = datetime(first_day.year, first_day.month, first_day.day, tzinfo=UTC)
        return {
            place: {
                "start": start,
                **{name: [v] * hours for name, v in (calm | self.weather(*place)).items()},
            }
            for place in places
        }

    def ask(self, **changes):
        tomorrow = datetime.now(ZoneInfo("America/Chicago")) + timedelta(days=1)
        self.departure = tomorrow.strftime("%Y-%m-%dT08:00")
        trip = {
            "origin": {"lat": DALLAS[0], "lon": DALLAS[1]},
            "destination": {"lat": DENVER[0], "lon": DENVER[1]},
            "departure": self.departure,
            "load_lb": 30_000,
            "interval_miles": 50,
        }
        return self.client.post("/api/trip/", trip | changes, content_type="application/json")

    def windy_in_the_west(self, mph):
        self.weather = lambda lat, lon: {"wind_mph": mph} if lat == 36.0 and lon < -102 else {}


class TripTests(EndpointTests):
    def test_a_calm_trip_recommends_the_fastest_route(self):
        answer = self.ask().json()
        best, other = answer["routes"]
        self.assertTrue(best["recommended"])
        self.assertFalse(other["recommended"])
        self.assertEqual((best["miles"], best["minutes"]), (800, 720))
        self.assertIn("a shorter drive: 12 h 0 min, against 13 h 0 min", best["reason"])

    def test_the_safer_route_comes_first_even_when_it_is_slower(self):
        self.windy_in_the_west(36)
        best, other = self.ask().json()["routes"]
        self.assertEqual(best["minutes"], 780)
        self.assertIn("fewer High miles: 0, against 50", best["reason"])
        self.assertEqual(other["miles_by_risk"]["high"], 50)
        self.assertEqual(other["miles_by_risk"]["low"], 750)

    def test_a_checkpoint_shows_its_eta_weather_risk_and_cause(self):
        self.windy_in_the_west(36)
        slow = self.ask(load_lb=42_000).json()["routes"][1]
        self.assertEqual(len(slow["checkpoints"]), 17)
        middle = slow["checkpoints"][8]
        self.assertEqual(middle["mile"], 400)
        # Six hours after 8 AM in Dallas it is 1 PM in New Mexico, which is an hour behind.
        self.assertEqual(middle["eta"], self.departure[:10] + "T13:00-07:00")
        self.assertEqual(middle["time_zone"], "America/Denver")
        self.assertEqual(middle["weather"]["wind_mph"], 36)
        self.assertEqual(middle["risk"], "severe")
        causes = {"wind": "high", "rain": "low", "snow": "low", "load": "severe"}
        self.assertEqual(middle["causes"], causes)

    def test_the_load_rule_needs_more_than_40000_lb(self):
        self.windy_in_the_west(36)
        checkpoint = self.ask(load_lb=40_000).json()["routes"][1]["checkpoints"][8]
        self.assertEqual(checkpoint["risk"], "high")

    def test_no_travel_weather_on_every_route_gives_a_clear_warning(self):
        self.weather = lambda lat, lon: {"wind_mph": 60}
        answer = self.ask().json()
        self.assertEqual(answer["notices"][0]["kind"], "no_travel")
        self.assertIn("Do not drive this trip as planned", answer["notices"][0]["text"])
        self.assertEqual(answer["routes"][0]["miles_by_risk"]["no_travel"], 800)

    def test_no_warning_when_one_route_is_free_of_no_travel_weather(self):
        self.windy_in_the_west(60)
        answer = self.ask().json()
        self.assertNotIn("no_travel", [notice["kind"] for notice in answer["notices"]])
        self.assertEqual(answer["routes"][0]["minutes"], 780)

    def test_a_trip_past_the_forecast_says_so_and_recommends_nothing(self):
        # Leave on the last evening of the forecast, so only the first hours have weather.
        departure = f"{self.last_day}T12:00"
        answer = self.ask(departure=departure).json()
        self.assertEqual(answer["notices"][0]["kind"], "no_forecast")
        self.assertIn("no complete weather forecast yet", answer["notices"][0]["text"])
        ends = f"ends during {self.last_day:%B} {self.last_day.day}."
        self.assertIn(ends, answer["notices"][0]["text"])
        for found in answer["routes"]:
            self.assertFalse(found["recommended"])
            self.assertGreater(found["miles_by_risk"]["low"], 0)
            self.assertGreater(found["miles_without_forecast"], 0)
            self.assertIsNone(found["checkpoints"][-1]["weather"])
            self.assertIsNone(found["checkpoints"][-1]["risk"])

    def test_fewer_than_three_routes_are_explained(self):
        (notice,) = self.ask().json()["notices"]
        self.assertIn("Only two truck routes were found", notice["text"])
        self.routes = self.routes[:1]
        answer = self.ask().json()
        self.assertIn("Only one truck route was found", answer["notices"][0]["text"])
        self.assertTrue(answer["routes"][0]["recommended"])


class FormTests(EndpointTests):
    def assert_refused(self, message, **changes):
        answer = self.ask(**changes)
        self.assertEqual(answer.status_code, 400)
        self.assertIn(message, str(answer.json()))

    def test_the_same_place_twice(self):
        here = {"lat": DALLAS[0], "lon": DALLAS[1]}
        self.assert_refused("are the same place", destination=here)

    def test_a_departure_in_the_past(self):
        self.assert_refused("in the past", departure="2020-01-01T08:00")

    def test_leaving_now_is_allowed(self):
        now = datetime.now(ZoneInfo("America/Chicago"))
        self.assertEqual(self.ask(departure=now.strftime("%Y-%m-%dT%H:%M")).status_code, 200)

    def test_other_wrong_values(self):
        self.assert_refused("load_lb", load_lb=80_001)
        self.assert_refused("load_lb", load_lb=-1)
        self.assert_refused("interval_miles", interval_miles=30)
        self.assert_refused("departure", departure="soon")
        self.assert_refused("origin", origin=None)


class HeatmapTests(EndpointTests):
    def heatmap(self, points, start):
        body = {"points": points, "start": start}
        return self.client.post("/api/heatmap/", body, content_type="application/json")

    def test_the_grid_of_a_trip_gets_49_hours_of_weather(self):
        self.windy_in_the_west(36)
        trip = self.ask().json()
        points = trip["grid"]["points"]
        weather = self.heatmap(points, trip["departure"]).json()
        for name in ("wind_mph", "rain_in_hr", "snow_in_hr"):
            self.assertEqual({len(hours) for hours in weather[name]}, {49})
            self.assertEqual(len(weather[name]), len(points))
        windy = [p["lat"] == 36 and p["lon"] < -102 for p in points]
        self.assertIn(True, windy)
        self.assertEqual([hours[0] == 36 for hours in weather["wind_mph"]], windy)

    def test_the_grid_surrounds_the_whole_route(self):
        grid = self.ask().json()["grid"]
        spacing = grid["spacing"]
        points = {(p["lat"], p["lon"]) for p in grid["points"]}
        for found in self.routes:
            for mile in range(0, 800, 10):
                lat, lon = found.at_mile(mile)[0]
                south, west = lat // spacing * spacing, lon // spacing * spacing
                for corner in ((0, 0), (0, 1), (1, 0), (1, 1)):
                    up, right = (step * spacing for step in corner)
                    self.assertIn((round(south + up, 2), round(west + right, 2)), points)

    def test_a_short_trip_gets_a_finer_grid(self):
        long_trip = self.ask().json()["grid"]
        self.routes = [build_route([DALLAS, (32.753, -97.333)], [(0, 0, 0), (1, 33, 2100)])]
        short_trip = self.ask().json()["grid"]
        self.assertLess(short_trip["spacing"], long_trip["spacing"])
        self.assertLessEqual(len(long_trip["points"]), 210)

    def test_hours_past_the_forecast_are_empty(self):
        weather = self.heatmap([{"lat": 40, "lon": -100}], f"{self.last_day}T12:00Z").json()
        (wind,) = weather["wind_mph"]
        self.assertEqual(wind[:11], [5] * 11)  # noon until 10 PM. The last row is 11 PM.
        self.assertEqual(wind[11:], [None] * 38)

    def test_too_many_points_are_refused(self):
        answer = self.heatmap([{"lat": 40, "lon": -100}] * 211, "2030-01-01T00:00Z")
        self.assertEqual(answer.status_code, 400)
