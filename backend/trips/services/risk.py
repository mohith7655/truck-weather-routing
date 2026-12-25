"""
The risk and load rules from the assessment PDF.

These are plain functions: numbers go in, a risk level comes out. They know
nothing about web requests or weather services, so every rule is easy to test.

How exact values are handled:
- Numbers are never rounded. 34.7 mph is below 35, so it is still Moderate.
- When two ranges share an edge, the riskier level wins. The PDF lists 0.25 in/hr
  of rain under both Moderate and High, so it counts as High.
- Where the PDF is exact, it is followed exactly. No Travel starts at 55 mph of
  wind, but only above 1.00 in/hr of rain and above 3.0 in/hr of snow.
"""

from enum import IntEnum


class RiskLevel(IntEnum):
    """The five levels in order. A bigger number is always worse."""

    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4


def wind_risk(mph):
    if mph >= 55:
        return RiskLevel.NO_TRAVEL
    if mph >= 45:
        return RiskLevel.SEVERE
    if mph >= 35:
        return RiskLevel.HIGH
    if mph >= 25:
        return RiskLevel.MODERATE
    return RiskLevel.LOW


def rain_risk(inches_per_hour):
    if inches_per_hour > 1.00:
        return RiskLevel.NO_TRAVEL
    if inches_per_hour >= 0.50:
        return RiskLevel.SEVERE
    if inches_per_hour >= 0.25:
        return RiskLevel.HIGH
    if inches_per_hour >= 0.10:
        return RiskLevel.MODERATE
    return RiskLevel.LOW


def snow_risk(inches_per_hour):
    if inches_per_hour > 3.0:
        return RiskLevel.NO_TRAVEL
    if inches_per_hour >= 2.0:
        return RiskLevel.SEVERE
    if inches_per_hour >= 1.0:
        return RiskLevel.HIGH
    if inches_per_hour >= 0.5:
        return RiskLevel.MODERATE
    return RiskLevel.LOW


def load_risk(wind_mph, load_lb):
    """
    The level the load rules ask for, or Low when neither rule applies.

    The PDF's other load rule, No Travel at 55 mph or more for any load, is
    already part of wind_risk.
    """
    if wind_mph >= 45 and load_lb > 30_000:
        return RiskLevel.NO_TRAVEL
    if wind_mph >= 35 and load_lb > 40_000:
        return RiskLevel.SEVERE
    return RiskLevel.LOW


def risk_by_cause(wind_mph, rain_in_hr, snow_in_hr, load_lb):
    """The level that each cause would give on its own, so the page can show why."""
    return {
        "wind": wind_risk(wind_mph),
        "rain": rain_risk(rain_in_hr),
        "snow": snow_risk(snow_in_hr),
        "load": load_risk(wind_mph, load_lb),
    }


def checkpoint_risk(wind_mph, rain_in_hr, snow_in_hr, load_lb):
    """
    The risk at one checkpoint: the worst of the weather and the load rules.

    Taking the worst means the load rules can raise the risk but never lower it.
    """
    return max(risk_by_cause(wind_mph, rain_in_hr, snow_in_hr, load_lb).values())
