"""
Hourly forecasts from Open-Meteo, a free weather service that needs no key.

It counts every place as one request and allows 600 a minute. So up to 100 places go into
one question, and answers are kept for an hour.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from math import floor

from django.core.cache import cache

from .http_client import get_json

URL = "https://api.open-meteo.com/v1/forecast"
FORECAST_DAYS = 16  # today is the first one
PLACES_PER_QUESTION = 100
QUESTIONS_AT_ONCE = 4
ONE_HOUR = 60 * 60

MAX_PLACES = 380  # for all checkpoints of one trip, which leaves enough for the heatmap


def add_weather(checkpoints):
    """
    Give each checkpoint the forecast for its own place and arrival time.

    Trips over about 1,250 miles with a checkpoint every 10 miles would need too many
    forecasts. On those, checkpoints close together share one.
    """
    grid = 0.01  # degrees, which is less than a mile
    while len({_round_to(c.position, grid) for c in checkpoints}) > MAX_PLACES:
        grid += 0.05  # about 3 miles
    places = {_round_to(c.position, grid) for c in checkpoints}
    etas = [c.eta.astimezone(UTC) for c in checkpoints]
    forecasts = get_forecasts(places, min(etas), max(etas))
    for checkpoint in checkpoints:
        forecast = forecasts.get(_round_to(checkpoint.position, grid))
        checkpoint.weather = weather_at(forecast, checkpoint.eta)


def get_forecasts(places, start, end):
    """
    Get hourly forecasts for many places, as {place: forecast}. Start and end are in UTC.

    Whole days are requested, so a small change of the departure time can reuse them.
    A place is missing from the answer when the trip starts after the forecast ends.
    """
    first_day = start.date()
    last_day = min((end + timedelta(hours=1)).date(), last_forecast_day())
    if first_day > last_day:
        return {}

    keys = {place: "weather:{},{}:{}:{}".format(*place, first_day, last_day) for place in places}
    remembered = cache.get_many(keys.values())
    forecasts = {place: remembered[key] for place, key in keys.items() if key in remembered}

    def ask(group):
        new = _ask(group, first_day, last_day)
        # Remember each answer right away, so it isn't lost when another question fails.
        cache.set_many({keys[place]: forecast for place, forecast in new.items()}, ONE_HOUR)
        return new

    missing = [place for place in places if place not in forecasts]
    groups = [
        missing[i : i + PLACES_PER_QUESTION] for i in range(0, len(missing), PLACES_PER_QUESTION)
    ]
    with ThreadPoolExecutor(QUESTIONS_AT_ONCE) as pool:
        for new in pool.map(ask, groups):
            forecasts |= new
    return forecasts


def last_forecast_day():
    return datetime.now(UTC).date() + timedelta(days=FORECAST_DAYS - 1)


def weather_at(forecast, moment):
    """
    The weather at a moment, or None when there is no forecast.

    Open-Meteo gives the steady wind at every full hour, so the nearest one counts. Rain,
    snow and gusts are for a whole hour and marked with its end. A truck that arrives at
    2:20 PM gets the wind at 2 PM, and the rain from 2 to 3 PM, which is marked 3 PM.
    """
    if forecast is None:
        return None
    hours = (moment - forecast["start"]) / timedelta(hours=1)
    nearest, end = floor(hours + 0.5), floor(hours) + 1
    if nearest < 0 or end >= len(forecast["wind_mph"]):
        return None
    weather = {
        "wind_mph": forecast["wind_mph"][nearest],
        "gust_mph": forecast["gust_mph"][end],
        "rain_in_hr": forecast["rain_in_hr"][end],
        "snow_in_hr": forecast["snow_in_hr"][end],
    }
    if None in weather.values():
        return None
    # The service sometimes lists gusts below the steady wind, which can't be true.
    weather["gust_mph"] = max(weather["gust_mph"], weather["wind_mph"])
    return weather


def _ask(places, first_day, last_day):
    """Ask for up to 100 places at once. The service converts to mph and inches for us."""
    params = {
        "latitude": ",".join(str(lat) for lat, _ in places),
        "longitude": ",".join(str(lon) for _, lon in places),
        "hourly": "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall",
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timezone": "GMT",
        "start_date": first_day.isoformat(),
        "end_date": last_day.isoformat(),
    }
    answer = get_json("The weather service", URL, params)
    answers = answer if isinstance(answer, list) else [answer]  # one place gives no list
    return {place: _read(found["hourly"]) for place, found in zip(places, answers, strict=True)}


def _read(hourly):
    return {
        "start": datetime.fromisoformat(hourly["time"][0]).replace(tzinfo=UTC),
        "wind_mph": hourly["wind_speed_10m"],
        "gust_mph": hourly["wind_gusts_10m"],
        # "rain" leaves out short local showers, so both are added together.
        "rain_in_hr": [
            None if None in (rain, showers) else round(rain + showers, 3)
            for rain, showers in zip(hourly["rain"], hourly["showers"], strict=True)
        ],
        "snow_in_hr": hourly["snowfall"],
    }


def _round_to(position, grid):
    return tuple(round(round(degrees / grid) * grid, 2) for degrees in position)
