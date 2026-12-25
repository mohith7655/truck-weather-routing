from django.test import SimpleTestCase

from trips.services.checkpoints import Checkpoint
from trips.services.ranking import Score, rank_routes, score_route
from trips.services.risk import RiskLevel


def score(no_travel=0, severe=0, high=0, average=0.5, minutes=600, unknown=0):
    miles = dict.fromkeys(RiskLevel, 0)
    miles |= {RiskLevel.NO_TRAVEL: no_travel, RiskLevel.SEVERE: severe, RiskLevel.HIGH: high}
    return Score(miles, unknown, average, minutes)


def checkpoint(risk, miles):
    return Checkpoint(0, (0, 0), None, miles, [], risk=risk)


class RankingTests(SimpleTestCase):
    """In each pair, the second route wins on one rule and is worse on every later rule."""

    def assert_second_wins(self, first, second, because):
        order, reasons = rank_routes([first, second])
        self.assertEqual(order, [1, 0])
        self.assertIn(because, reasons[1])

    def test_no_travel_miles_come_before_everything(self):
        self.assert_second_wins(
            score(no_travel=0.1),
            score(severe=300, high=300, average=3, minutes=900),
            "fewer No Travel miles: 0, against 0.1",
        )

    def test_rule_1_fewest_severe_miles(self):
        self.assert_second_wins(
            score(severe=20),
            score(severe=10, high=300, average=2, minutes=900),
            "fewer Severe miles: 10, against 20",
        )

    def test_rule_2_fewest_high_miles_when_severe_miles_tie(self):
        self.assert_second_wins(
            score(severe=10, high=40),
            score(severe=10, high=30.5, average=2, minutes=900),
            "fewer High miles: 30.5, against 40",
        )

    def test_rule_3_lowest_average_risk_when_high_miles_tie(self):
        self.assert_second_wins(
            score(severe=10, high=30, average=0.9),
            score(severe=10, high=30, average=0.8, minutes=900),
            "a lower average risk: 0.80, against 0.90",
        )

    def test_rule_4_shortest_drive_when_the_risk_ties(self):
        self.assert_second_wins(
            score(severe=10, high=30, average=0.8, minutes=605),
            score(severe=10, high=30, average=0.8, minutes=599),
            "a shorter drive: 9 h 59 min, against 10 h 5 min",
        )

    def test_routes_that_tie_on_everything_keep_their_order(self):
        order, reasons = rank_routes([score(), score()])
        self.assertEqual(order, [0, 1])
        self.assertIn("exactly equal", reasons[1])

    def test_when_all_have_no_travel_miles_the_fewest_wins(self):
        order, reasons = rank_routes([score(no_travel=30), score(no_travel=5), score(no_travel=12)])
        self.assertEqual(order, [1, 2, 0])
        # It is only the least risky one. An unsafe route is never called recommended.
        self.assertTrue(reasons[1].startswith("Least risky because it has fewer No Travel miles"))
        self.assertIn("on the least risky route", reasons[0])

    def test_a_single_route_needs_no_comparison(self):
        order, reasons = rank_routes([score()])
        self.assertEqual(order, [0])
        self.assertIn("only truck route", reasons[0])

    def test_the_others_are_compared_with_the_recommended_route(self):
        order, reasons = rank_routes([score(high=40), score(), score(severe=5)])
        self.assertEqual(order, [1, 0, 2])
        self.assertEqual(
            reasons[1],
            "Recommended because it has fewer High miles: 0, against 40 on the next best route.",
        )
        self.assertEqual(
            reasons[2],
            "Not recommended because it has more Severe miles: 5, against 0 on the recommended route.",
        )

    def test_a_missing_forecast_means_no_recommendation(self):
        order, reasons = rank_routes([score(), score(unknown=120.5)])
        self.assertIsNone(order)
        self.assertIn("another route", reasons[0])
        self.assertIn("120.5 miles have no forecast", reasons[1])


class ScoreTests(SimpleTestCase):
    def test_miles_are_added_up_for_each_level(self):
        points = [(RiskLevel.LOW, 5), (RiskLevel.HIGH, 10), (RiskLevel.LOW, 7.5), (None, 2.5)]
        result = score_route([checkpoint(*point) for point in points], seconds=5430)
        self.assertEqual(result.miles[RiskLevel.LOW], 12.5)
        self.assertEqual(result.miles[RiskLevel.HIGH], 10)
        self.assertEqual(result.miles_without_forecast, 2.5)
        self.assertEqual(result.minutes, 90)

    def test_longer_stretches_weigh_more_in_the_average(self):
        # 30 miles at Low (0) and 10 miles at No Travel (4) give 40 / 40 = 1
        points = [checkpoint(RiskLevel.LOW, 30), checkpoint(RiskLevel.NO_TRAVEL, 10)]
        self.assertEqual(score_route(points, 0).average_risk, 1)

    def test_a_tiny_dangerous_stretch_never_rounds_to_zero(self):
        points = [checkpoint(RiskLevel.LOW, 100), checkpoint(RiskLevel.NO_TRAVEL, 0.02)]
        self.assertEqual(score_route(points, 0).miles[RiskLevel.NO_TRAVEL], 0.1)

    def test_without_any_forecast_there_is_no_average(self):
        self.assertIsNone(score_route([checkpoint(None, 10)], 0).average_risk)
