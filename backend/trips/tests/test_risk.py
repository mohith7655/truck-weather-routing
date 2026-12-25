import json
import re

from django.conf import settings
from django.test import SimpleTestCase

from trips.services.risk import (
    RiskLevel,
    checkpoint_risk,
    rain_risk,
    risk_by_cause,
    snow_risk,
    wind_risk,
)

LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL = RiskLevel


class WeatherThresholdTests(SimpleTestCase):
    """Each threshold is tested just below its edge and exactly on it."""

    def check(self, rule, cases):
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(rule(value), expected)

    def test_wind_mph(self):
        self.check(wind_risk, [
            (0, LOW),
            (24.9, LOW),
            (25, MODERATE),
            (34, MODERATE),
            (34.9, MODERATE),
            (35, HIGH),
            (44, HIGH),
            (44.9, HIGH),
            (45, SEVERE),
            (54, SEVERE),
            (54.9, SEVERE),
            (55, NO_TRAVEL),
            (90, NO_TRAVEL),
        ])

    def test_rain_inches_per_hour(self):
        self.check(rain_risk, [
            (0, LOW),
            (0.099, LOW),
            (0.10, MODERATE),
            (0.249, MODERATE),
            (0.25, HIGH),
            (0.499, HIGH),
            (0.50, SEVERE),
            (1.00, SEVERE),
            (1.001, NO_TRAVEL),
            (4, NO_TRAVEL),
        ])

    def test_snow_inches_per_hour(self):
        self.check(snow_risk, [
            (0, LOW),
            (0.499, LOW),
            (0.5, MODERATE),
            (0.999, MODERATE),
            (1.0, HIGH),
            (1.999, HIGH),
            (2.0, SEVERE),
            (3.0, SEVERE),
            (3.001, NO_TRAVEL),
            (8, NO_TRAVEL),
        ])

    def test_missing_weather_is_an_error_and_never_counts_as_low(self):
        for rule in (wind_risk, rain_risk, snow_risk):
            with self.subTest(rule=rule.__name__), self.assertRaises(TypeError):
                rule(None)


class LoadRuleTests(SimpleTestCase):
    """Dry weather, so only the wind and the load decide the risk."""

    def check(self, cases):
        for wind_mph, load_lb, expected in cases:
            with self.subTest(wind_mph=wind_mph, load_lb=load_lb):
                self.assertEqual(checkpoint_risk(wind_mph, 0, 0, load_lb), expected)

    def test_45_to_54_mph_is_no_travel_above_30000_lb(self):
        self.check([
            (45, 30_000, SEVERE),
            (45, 30_001, NO_TRAVEL),
            (54.9, 30_001, NO_TRAVEL),
            (44.9, 30_001, HIGH),
        ])

    def test_35_to_44_mph_is_severe_above_40000_lb(self):
        self.check([
            (35, 40_000, HIGH),
            (35, 40_001, SEVERE),
            (44.9, 40_001, SEVERE),
            (34.9, 40_001, MODERATE),
        ])

    def test_55_mph_is_no_travel_for_any_load(self):
        self.check([
            (55, 0, NO_TRAVEL),
            (55, 30_000, NO_TRAVEL),
            (55, 45_000, NO_TRAVEL),
        ])


class CheckpointRiskTests(SimpleTestCase):
    def test_calm_weather_is_low(self):
        self.assertEqual(checkpoint_risk(5, 0, 0, load_lb=45_000), LOW)

    def test_the_worst_of_wind_rain_and_snow_wins(self):
        self.assertEqual(checkpoint_risk(50, 0.15, 0.7, load_lb=10_000), SEVERE)
        self.assertEqual(checkpoint_risk(30, 0.70, 0.7, load_lb=10_000), SEVERE)
        self.assertEqual(checkpoint_risk(30, 0.15, 2.5, load_lb=10_000), SEVERE)

    def test_load_rules_never_lower_the_risk(self):
        # The load rule alone says Severe, but this much rain is already No Travel.
        self.assertEqual(checkpoint_risk(40, 1.5, 0, load_lb=45_000), NO_TRAVEL)

    def test_a_heavy_load_only_matters_in_strong_wind(self):
        self.assertEqual(checkpoint_risk(10, 0.30, 0, load_lb=45_000), HIGH)

    def test_each_cause_has_its_own_level(self):
        causes = risk_by_cause(40, 0.15, 2.5, load_lb=45_000)
        expected = {"wind": HIGH, "rain": MODERATE, "snow": SEVERE, "load": SEVERE}
        self.assertEqual(causes, expected)


class SameRulesOnThePageTests(SimpleTestCase):
    """The page colors its heatmap with its own copy of the numbers. It must stay the same."""

    def test_every_level_starts_at_the_same_number(self):
        page = (settings.BASE_DIR.parent / "frontend/src/risk.ts").read_text(encoding="utf-8")
        for cause, rule in {"wind": wind_risk, "rain": rain_risk, "snow": snow_risk}.items():
            starts = json.loads(re.search(rf"{cause}: .*starts: (\[.+?\])", page)[1])
            for level, start in enumerate(starts):
                with self.subTest(cause=cause, start=start):
                    self.assertEqual(rule(start + 0.001), level)
                    self.assertEqual(rule(start - 0.001), max(level - 1, LOW))
