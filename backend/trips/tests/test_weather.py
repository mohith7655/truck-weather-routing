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

    def at(self, hour, minute=0):
        return weather.weather_at(self.forecast, MIDNIGHT + timedelta(hours=hour, minutes=minute))

    def test_rain_snow_and_gusts_come_from_the_hour_the_truck_is_in(self):
        # 2 to 3 PM is marked 3 PM, which is row 15
        for minute, row in ((0, 15), (20, 15), (59, 15), (60, 16)):
            for name in ("rain_in_hr", "snow_in_hr", "gust_mph"):
                with self.subTest(minute=minute, name=name):
                    self.assertEqual(self.at(14, minute)[name], row)

    def test_the_wind_comes_from_the_nearest_full_hour(self):
        for minute, row in ((0, 14), (29, 14), (30, 15), (60, 15), (90, 16)):
            with self.subTest(minute=minute):
                self.assertEqual(self.at(14, minute)["wind_mph"], row)

    def test_gusts_are_never_shown_below_the_steady_wind(self):
        self.forecast["gust_mph"][15] = 5
        self.assertEqual(self.at(14)["gust_mph"], 14)

    def test_outside_the_forecast_there_is_no_weather(self):
        self.assertEqual(self.at(22, 59)["rain_in_hr"], 23)
        self.assertIsNone(self.at(23))
        self.assertIsNone(self.at(-2))
        self.assertIsNone(weather.weather_at(None, MIDNIGHT))

    def test_a_missing_value_is_never_treated_as_calm_weather(self):
        self.forecast["snow_in_hr"][15] = None
        self.assertIsNone(self.at(14))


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
        self.assertEqual([c.weather["wind_mph"] for c in checkpoints], [3, 9])
        self.assertEqual([c.weather["gust_mph"] for c in checkpoints], [13, 20])

    def places_asked_for(self, *lats):
        weather.add_weather([self.checkpoint(lat, 1) for lat in lats])
        return [lat for question in self.questions for lat in question["latitude"].split(",")]

    def test_each_checkpoint_gets_the_forecast_for_its_own_spot(self):
        self.assertEqual(set(self.places_asked_for(40.014, 40.046)), {"40.01", "40.05"})

    def test_routes_on_the_same_road_share_its_forecasts(self):
        self.assertEqual(self.places_asked_for(40.014, 40.014), ["40.01"])

    def test_checkpoints_past_the_forecast_have_no_weather(self):
        checkpoints = [self.checkpoint(40, 0), self.checkpoint(41, 24 * 20)]
        weather.add_weather(checkpoints)
        self.assertIsNotNone(checkpoints[0].weather)
        self.assertIsNone(checkpoints[1].weather)

    def test_one_trip_stays_below_the_limit_for_a_minute(self):
        self.assertLess(weather.MAX_PLACES + heatmap.MAX_POINTS, 600)

    def test_only_a_very_long_trip_shares_forecasts(self):
        most = weather.MAX_PLACES
        self.assertEqual(len(self.places_asked_for(*(20 + n / 20 for n in range(most)))), most)
        self.questions.clear()
        asked = len(self.places_asked_for(*(20 + n / 20 for n in range(800))))
        self.assertLessEqual(asked, most)
        self.assertGreater(asked, most / 2)
