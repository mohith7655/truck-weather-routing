"""Compares the routes, picks the safest one and says why."""

from dataclasses import dataclass

from .risk import RiskLevel

# What each number of Score.ranking() means, when it is better and when it is worse.
RULES = (
    ("fewer No Travel miles", "more No Travel miles"),
    ("fewer Severe miles", "more Severe miles"),
    ("fewer High miles", "more High miles"),
    ("a lower average risk", "a higher average risk"),
    ("the same weather risk and a shorter drive", "the same weather risk but a longer drive"),
)


@dataclass
class Score:
    """The numbers that routes are compared by, rounded the way the page shows them."""

    miles: dict  # miles at each risk level
    miles_without_forecast: float
    average_risk: float | None  # Low counts as 0 and No Travel as 4
    minutes: int

    def ranking(self):
        """
        Lower is better. Python compares the first numbers and only looks at the next ones
        when those are equal. That is how the assessment's list of preferences works.
        """
        return (
            self.miles[RiskLevel.NO_TRAVEL],
            self.miles[RiskLevel.SEVERE],
            self.miles[RiskLevel.HIGH],
            self.average_risk,
            self.minutes,
        )


def score_route(checkpoints, seconds):
    """Add up the miles at each risk level. Longer stretches weigh more in the average."""
    miles = dict.fromkeys(RiskLevel, 0)
    without_forecast = 0
    for checkpoint in checkpoints:
        if checkpoint.risk is None:
            without_forecast += checkpoint.miles_covered
        else:
            miles[checkpoint.risk] += checkpoint.miles_covered

    known = sum(miles.values())
    average = sum(level * miles[level] for level in RiskLevel) / known if known else None
    return Score(
        miles={level: _round_miles(miles[level]) for level in RiskLevel},
        miles_without_forecast=_round_miles(without_forecast),
        average_risk=None if average is None else round(average, 2),
        minutes=round(seconds / 60),
    )


def rank_routes(scores):
    """
    Return the positions of the routes from best to worst, and a reason for each route.

    When part of a route has no forecast, a fair comparison is impossible. The routes then
    keep their order and none is recommended, which the first answer shows with None.
    """
    if any(score.miles_without_forecast for score in scores):
        return None, [_no_forecast_reason(score) for score in scores]

    order = sorted(range(len(scores)), key=lambda i: scores[i].ranking())
    if len(order) == 1:
        return order, ["This is the only truck route that was found."]
    best, next_best = scores[order[0]], scores[order[1]]
    # A route with No Travel miles can be the least risky one, but it is never recommended.
    title = "Least risky" if best.miles[RiskLevel.NO_TRAVEL] else "Recommended"
    reasons = [
        _compare(best, next_best, title, "the next best route")
        if score is best
        else _compare(score, best, "Not recommended", f"the {title.lower()} route")
        for score in scores
    ]
    return order, reasons


def _compare(score, other, verdict, other_name):
    """Explain a verdict with the first rule on which two routes differ."""
    pairs = zip(score.ranking(), other.ranking(), RULES, strict=True)
    for position, (mine, theirs, (better, worse)) in enumerate(pairs):
        if mine != theirs:
            trait = better if mine < theirs else worse
            mine, theirs = (_show(position, value) for value in (mine, theirs))
            return f"{verdict} because it has {trait}: {mine}, against {theirs} on {other_name}."
    return f"{verdict}, but it is exactly equal to {other_name}."


def _show(position, value):
    if position < 3:
        return f"{value:g}"
    if position == 3:
        return f"{value:.2f}"
    hours, minutes = divmod(value, 60)
    return f"{hours} h {minutes} min" if hours else f"{minutes} min"


def _no_forecast_reason(score):
    if score.miles_without_forecast:
        return f"Not compared, because {score.miles_without_forecast:g} miles have no forecast."
    return "Not compared, because another route has miles without a forecast."


def _round_miles(miles):
    """Round to 0.1, but never down to 0, so a short dangerous stretch is not lost."""
    return max(round(miles, 1), 0.1) if miles > 0 else 0
