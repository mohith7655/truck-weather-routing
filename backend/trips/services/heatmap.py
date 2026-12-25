"""The weather around the routes for the 48 hours after departure, for the map's heatmap."""

from datetime import timedelta
from math import ceil

from .weather import get_forecasts, weather_at

HOURS = 48
MAX_POINTS = 150
SPACINGS = (0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.75, 1, 1.5, 2, 3)  # degrees
STEP_MILES = 2


def corridor_grid(routes):
    """
    Lay a square grid over the land around the routes.

    A short trip gets a fine grid and a long trip a coarser one, because every grid point
    is one weather request. The page sends these points back to ask for the heatmap, so
    the server has nothing to remember.
    """
    positions = [
        route.at_mile(step * STEP_MILES)[0]
        for route in routes
        for step in range(ceil(route.miles[-1] / STEP_MILES))
    ]
    for spacing in SPACINGS:
        near = {(round(lat / spacing), round(lon / spacing)) for lat, lon in positions}
        around = [(row, column) for row in (-1, 0, 1) for column in (-1, 0, 1)]
        grid = {(row + up, column + right) for row, column in near for up, right in around}
        if len(grid) <= MAX_POINTS:
            break
    points = [
        {"lat": round(row * spacing, 2), "lon": round(column * spacing, 2)}
        for row, column in sorted(grid)
    ]
    return {"spacing": spacing, "points": points}


def corridor_weather(points, start):
    """
    The wind, rain and snow at every point, from the start until 48 hours later.

    The page gets all 49 hours at once, so moving its slider needs no more requests. Hours
    past the end of the forecast are None.
    """
    forecasts = get_forecasts(points, start, start + timedelta(hours=HOURS))
    moments = [start + timedelta(hours=hour) for hour in range(HOURS + 1)]
    weather = [[weather_at(forecasts.get(point), moment) for moment in moments] for point in points]
    return {
        name: [[found and found[name] for found in hours] for hours in weather]
        for name in ("wind_mph", "rain_in_hr", "snow_in_hr")
    }
