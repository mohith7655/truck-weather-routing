from datetime import UTC, date, datetime, timedelta
from unittest.mock import Mock, patch

from django.core.cache import cache
from django.test import SimpleTestCase

from trips.services import heatmap, weather
from trips.services.checkpoints import Checkpoint
from trips.services.http_client import ServiceUnavailable

GET = "trips.services.http_client.session.get"
TODAY = date(2026, 12, 25)
MIDNIGHT = datetime(2026, 12, 26, tzinfo=UTC)


def answer_for(params):
    """A stand-in for Open-Meteo: at every place, the wind in mph is the number of the hour."""
    first, last = (date.fromisoformat(params[name]) for name in ("start_date", "end_date"))
    hours = ((last - first).days + 1) * 24
    start = datetime(first.year, first.month, first.day)
    hourly = {
        "time": [(start + timedelta(hours=h)).isoformat(timespec="minutes") for h in range(hours)],
        "wind_speed_10m": list(range(hours)),
        "wind_gusts_10m": [h + 10 for h in range(hours)],
        "rain": [0.1] * hours,
        "showers": [0.2] * hours,
        "snowfall": [0] * hours,
    }
    places = params["latitude"].split(",")
    return [{"hourly": hourly}] * len(places) if len(places) > 1 else {"hourly": hourly}


class HourTests(SimpleTestCase):
    """The number in each row is the hour it is marked with."""

    def setUp(self):
        rows = list(range(24))
        names = ("wind_mph", "gust_mph", "rain_in_hr", "snow_in_hr")
        self.forecast = {"start": MIDNIGHT, **{name: list(rows) for name in names}}

    def row(self, hour, minute=0):
        moment = MIDNIGHT + timedelta(hours=hour, minutes=minute)
        found = weather.weather_at(self.forecast, moment)
        return found and found["wind_mph"]

    def test_an_arrival_gets_the_hour_it_falls_in(self):
        # 2 to 3 PM is marked 3 PM, which is row 15
        for minute in (0, 20, 59):
            with self.subTest(minute=minute):
                self.assertEqual(self.row(14, minute), 15)
        self.assertEqual(self.row(15), 16)

    def test_outside_the_forecast_there_is_no_weather(self):
        self.assertEqual(self.row(22, 59), 23)
        self.assertIsNone(self.row(23))
        self.assertIsNone(self.row(-2))
        self.assertIsNone(weather.weather_at(None, MIDNIGHT))

    def test_a_missing_value_is_never_treated_as_calm_weather(self):
        self.forecast["snow_in_hr"][15] = None
        self.assertIsNone(self.row(14))


@patch("trips.services.weather.last_forecast_day", lambda: TODAY + timedelta(days=15))
class ForecastTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        patcher = patch(GET)
        self.get = patcher.start()
        self.get.side_effect = self.answer
        self.addCleanup(patcher.stop)
        self.questions = []

    def answer(self, url, params, **options):
        self.questions.append(params)
        return Mock(status_code=200, json=lambda: answer_for(params))

    def ask(self, places, start=MIDNIGHT, end=MIDNIGHT + timedelta(hours=5)):
        return weather.get_forecasts(places, start, end)

    def test_asks_for_mph_and_inches(self):
        self.ask([(40.0, -100.0)])
        self.assertEqual(self.questions[0]["wind_speed_unit"], "mph")
        self.assertEqual(self.questions[0]["precipitation_unit"], "inch")

    def test_showers_count_as_rain(self):
        forecast = self.ask([(40.0, -100.0)])[(40.0, -100.0)]
        self.assertEqual(forecast["rain_in_hr"][0], 0.3)

    def test_gusts_are_never_shown_below_the_steady_wind(self):
        one_day = {"start_date": "2026-12-26", "end_date": "2026-12-26"}
        answer = answer_for({"latitude": "40.0", **one_day})
        answer["hourly"]["wind_gusts_10m"] = [5] * 24
        self.get.side_effect = None
        self.get.return_value = Mock(status_code=200, json=lambda: answer)
        forecast = self.ask([(40.0, -100.0)])[(40.0, -100.0)]
        self.assertEqual(forecast["wind_mph"][:8], [0, 1, 2, 3, 4, 5, 6, 7])
        self.assertEqual(forecast["gust_mph"][:8], [5, 5, 5, 5, 5, 5, 6, 7])

    def test_places_go_out_in_groups_of_100(self):
        places = [(30 + n / 10, -100.0) for n in range(250)]
        self.assertEqual(set(self.ask(places)), set(places))
        sizes = sorted(len(question["latitude"].split(",")) for question in self.questions)
        self.assertEqual(sizes, [50, 100, 100])

    def test_only_new_places_are_asked_for(self):
        self.ask([(40.0, -100.0), (41.0, -100.0)])
        self.ask([(41.0, -100.0), (42.0, -100.0)])
        self.assertEqual([q["latitude"] for q in self.questions], ["40.0,41.0", "42.0"])

    def test_a_refused_question_does_not_lose_the_other_answers(self):
        def refuse_the_small_group(url, params, **options):
            if len(params["latitude"].split(",")) < 100:
                return Mock(status_code=429, text="")
            return self.answer(url, params)

        places = [(30 + n / 10, -100.0) for n in range(150)]
        self.get.side_effect = refuse_the_small_group
        with self.assertRaises(ServiceUnavailable), self.assertLogs("trips"):
            self.ask(places)
        self.get.side_effect = self.answer
        self.assertEqual(len(self.ask(places)), 150)

        sizes = [len(question["latitude"].split(",")) for question in self.questions]
        self.assertEqual(sizes, [100, 50])

    def test_the_last_arrival_is_included_when_it_needs_the_next_day(self):
        # 11:30 PM is in the hour marked midnight, which belongs to the next day.
        self.ask([(40.0, -100.0)], end=MIDNIGHT + timedelta(hours=23, minutes=30))
        self.assertEqual(self.questions[0]["end_date"], "2026-12-27")

    def test_never_asks_past_the_end_of_the_forecast(self):
        self.ask([(40.0, -100.0)], end=MIDNIGHT + timedelta(days=30))
        self.assertEqual(self.questions[0]["end_date"], "2027-01-09")

    def test_a_trip_after_the_forecast_asks_nothing(self):
        start = MIDNIGHT + timedelta(days=20)
        self.assertEqual(self.ask([(40.0, -100.0)], start, start), {})
        self.assertEqual(self.questions, [])

    def checkpoint(self, lat, hours):
        return Checkpoint(0, (lat, -100.0), MIDNIGHT + timedelta(hours=hours), 10, [])

    def test_each_checkpoint_gets_the_weather_at_its_own_eta(self):
        checkpoints = [self.checkpoint(40, 2.5), self.checkpoint(41, 9)]
        weather.add_weather(checkpoints)
        self.assertEqual([c.weather["wind_mph"] for c in checkpoints], [3, 10])
        self.assertEqual(checkpoints[0].weather["gust_mph"], 13)

    def test_checkpoints_close_together_share_a_forecast(self):
        weather.add_weather([self.checkpoint(40.01, 1), self.checkpoint(40.04, 1)])
        self.assertEqual(self.questions[0]["latitude"], "40.0")

    def test_checkpoints_past_the_forecast_have_no_weather(self):
        checkpoints = [self.checkpoint(40, 0), self.checkpoint(41, 24 * 20)]
        weather.add_weather(checkpoints)
        self.assertIsNotNone(checkpoints[0].weather)
        self.assertIsNone(checkpoints[1].weather)

    def test_one_trip_stays_below_the_limit_for_a_minute(self):
        self.assertLess(weather.MAX_PLACES + heatmap.MAX_POINTS, 600)

    def test_a_very_long_trip_uses_a_wider_grid(self):
        weather.add_weather([self.checkpoint(20 + n / 20, 1) for n in range(800)])
        asked = sum(len(question["latitude"].split(",")) for question in self.questions)
        self.assertLessEqual(asked, weather.MAX_PLACES)
        self.assertGreater(asked, weather.MAX_PLACES / 2)
