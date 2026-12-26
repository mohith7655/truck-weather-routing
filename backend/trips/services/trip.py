"""Plans a whole trip: routes, checkpoints, weather, risk and a recommendation."""

from .checkpoints import place_checkpoints
from .heatmap import corridor_grid
from .ranking import rank_routes, score_route
from .risk import RiskLevel, checkpoint_risk, risk_by_cause
from .route import Trip
from .routing import WANTED_ROUTES, find_routes, routing_service
from .weather import add_weather, last_forecast_day


def plan_trip(origin, destination, departure, load_lb, interval_miles):
    """Find routes, check the weather along each one and rank them, best first."""
    routes = find_routes(Trip(origin, destination, departure, load_lb))
    stops = [place_checkpoints(route, interval_miles, departure) for route in routes]
    # All routes go into one weather request, because they often share part of the road.
    everything = [checkpoint for checkpoints in stops for checkpoint in checkpoints]
    add_weather(everything)
    for checkpoint in everything:
        add_risk(checkpoint, load_lb)

    scores = [
        score_route(checkpoints, route.seconds[-1])
        for route, checkpoints in zip(routes, stops, strict=True)
    ]
    order, reasons = rank_routes(scores)
    plans = [
        {
            "roads": routes[i].roads,
            "miles": round(routes[i].miles[-1], 1),
            "minutes": scores[i].minutes,
            "miles_by_risk": {_name(level): scores[i].miles[level] for level in RiskLevel},
            "miles_without_forecast": scores[i].miles_without_forecast,
            "average_risk": scores[i].average_risk,
            "recommended": order is not None and i == order[0],
            "reason": reasons[i],
            "checkpoints": [_describe(checkpoint) for checkpoint in stops[i]],
        }
        for i in order or range(len(routes))
    ]
    return {
        "departure": departure,
        "routes": plans,
        "notices": _notices(scores),
        "grid": corridor_grid(routes),
        "credit": routing_service().CREDIT,
    }


def add_risk(checkpoint, load_lb):
    """Work out the risk at a checkpoint. Without a forecast, there is no risk level."""
    weather = checkpoint.weather
    if weather:
        values = weather["wind_mph"], weather["rain_in_hr"], weather["snow_in_hr"], load_lb
        checkpoint.risk = checkpoint_risk(*values)
        checkpoint.causes = risk_by_cause(*values)


def _describe(checkpoint):
    """Turn a checkpoint into plain values for the page."""
    lat, lon = checkpoint.position
    return {
        "mile": round(checkpoint.mile, 1),
        "lat": round(lat, 5),
        "lon": round(lon, 5),
        "eta": checkpoint.eta.isoformat(timespec="minutes"),
        "time_zone": checkpoint.eta.tzinfo.key,
        "weather": checkpoint.weather,
        "risk": None if checkpoint.risk is None else _name(checkpoint.risk),
        "causes": checkpoint.causes and {c: _name(r) for c, r in checkpoint.causes.items()},
        # The map wants the longitude first.
        "line": [[round(lon, 5), round(lat, 5)] for lat, lon in checkpoint.line],
    }


def _name(level):
    return level.name.lower()  # such as "no_travel"


def _notices(scores):
    """Things the driver must know about the whole trip. The page styles each kind."""
    notices = []
    if any(score.miles_without_forecast for score in scores):
        last_day = last_forecast_day()  # the service often covers only a part of this day
        text = (
            "This trip has no complete weather forecast yet, so no route is recommended. "
            f"The forecast currently ends during {last_day:%B} {last_day.day}."
        )
        notices.append({"kind": "no_forecast", "text": text})
    elif all(score.miles[RiskLevel.NO_TRAVEL] for score in scores):
        text = (
            "Do not drive this trip as planned. Every route crosses No Travel weather. "
            "Try another departure time."
        )
        notices.append({"kind": "no_travel", "text": text})
    if len(scores) < WANTED_ROUTES:
        found = "Only one truck route was" if len(scores) == 1 else "Only two truck routes were"
        text = f"{found} found. Other options were too similar, far slower or outside the US."
        notices.append({"kind": "fewer_routes", "text": text})
    return notices
