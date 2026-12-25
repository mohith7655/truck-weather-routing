from datetime import UTC, datetime, timedelta

from django.test import SimpleTestCase

from trips.services.checkpoints import departure_in_utc, is_abroad, place_checkpoints
from trips.services.route import build_route

DALLAS = (32.776, -96.797)
DENVER = (39.739, -104.985)
CHICAGO = (41.878, -87.63)
MILWAUKEE = (43.039, -87.906)

NOON = datetime(2026, 12, 26, 12, tzinfo=UTC)


def straight_route(miles, hours, start=DALLAS, end=DENVER):
    return build_route([start, end], [(0, 0, 0), (1, miles, hours * 3600)])


class PlacementTests(SimpleTestCase):
    def miles(self, length, interval):
        checkpoints = place_checkpoints(straight_route(length, 1), interval, NOON)
        return [checkpoint.mile for checkpoint in checkpoints]

    def test_start_every_interval_and_end(self):
        self.assertEqual(self.miles(45, 10), [0, 10, 20, 30, 40, 45])
        self.assertEqual(self.miles(60, 25), [0, 25, 50, 60])
        self.assertEqual(self.miles(120, 50), [0, 50, 100, 120])

    def test_the_end_is_not_added_twice(self):
        self.assertEqual(self.miles(50, 25), [0, 25, 50])

    def test_a_trip_shorter_than_the_interval_has_a_start_and_an_end(self):
        self.assertEqual(self.miles(7, 10), [0, 7])

    def test_each_checkpoint_covers_the_road_halfway_to_its_neighbors(self):
        checkpoints = place_checkpoints(straight_route(45, 1), 10, NOON)
        covered = [checkpoint.miles_covered for checkpoint in checkpoints]
        self.assertEqual(covered, [5, 10, 10, 10, 7.5, 2.5])
        self.assertEqual(sum(covered), 45)

    def test_the_pieces_of_road_join_up_without_gaps(self):
        checkpoints = place_checkpoints(straight_route(45, 1), 10, NOON)
        self.assertEqual(checkpoints[0].line[0], DALLAS)
        self.assertEqual(checkpoints[-1].line[-1], DENVER)
        for this, following in zip(checkpoints, checkpoints[1:], strict=False):
            self.assertEqual(this.line[-1], following.line[0])

    def test_every_checkpoint_is_a_point_on_its_own_piece_of_road(self):
        for checkpoint in place_checkpoints(straight_route(45, 1), 10, NOON):
            self.assertIn(checkpoint.position, checkpoint.line)


class BorderTests(SimpleTestCase):
    def test_canada_and_mexico_are_abroad(self):
        toronto, tijuana = (43.7, -79.4), (32.5, -117.0)
        self.assertTrue(is_abroad(toronto))
        self.assertTrue(is_abroad(tijuana))

    def test_the_us_and_the_sea_are_not(self):
        detroit, el_paso, knox_indiana = (42.33, -83.05), (31.76, -106.49), (41.3, -86.6)
        juneau_alaska, atlantic = (58.3, -134.4), (38.0, -70.0)
        for place in (detroit, el_paso, knox_indiana, juneau_alaska, atlantic):
            with self.subTest(place=place):
                self.assertFalse(is_abroad(place))


class EtaTests(SimpleTestCase):
    def etas(self, route, interval, departure):
        return [checkpoint.eta for checkpoint in place_checkpoints(route, interval, departure)]

    def test_eta_is_the_departure_plus_the_driving_time(self):
        etas = self.etas(straight_route(miles=100, hours=2), 25, NOON)
        self.assertEqual(etas, [NOON + timedelta(minutes=30 * step) for step in range(5)])

    def test_slow_and_fast_roads_give_uneven_etas(self):
        # 50 miles in 60 minutes through the city, then 50 miles in 40 minutes on a highway
        middle = (36, -101)
        marks = [(0, 0, 0), (1, 50, 3600), (2, 100, 6000)]
        etas = self.etas(build_route([DALLAS, middle, DENVER], marks), 25, NOON)
        minutes = [(eta - NOON).total_seconds() / 60 for eta in etas]
        self.assertEqual([round(m) for m in minutes], [0, 30, 60, 80, 100])

    def test_etas_use_the_local_time_of_each_place(self):
        # Leave Dallas at 8 AM Central. Twelve hours later it is 8 PM there, 7 PM in Denver.
        departure = departure_in_utc(DALLAS, datetime(2026, 12, 26, 8))
        etas = self.etas(straight_route(miles=800, hours=12), 50, departure)
        self.assertEqual(etas[0].isoformat(), "2026-12-26T08:00:00-06:00")
        self.assertEqual(etas[-1].isoformat(), "2026-12-26T19:00:00-07:00")

    def test_a_night_when_the_clocks_go_forward(self):
        # 6 hours from 10 PM is 5 AM, because the clocks skip 2 AM to 3 AM on March 14, 2027.
        route = straight_route(miles=90, hours=6, start=CHICAGO, end=MILWAUKEE)
        departure = departure_in_utc(CHICAGO, datetime(2027, 3, 13, 22))
        self.assertEqual(self.etas(route, 50, departure)[-1].isoformat(), "2027-03-14T05:00:00-05:00")

    def test_a_night_when_the_clocks_go_back(self):
        # 6 hours from 10 PM is 3 AM, because 1 AM to 2 AM happens twice on November 7, 2027.
        route = straight_route(miles=90, hours=6, start=CHICAGO, end=MILWAUKEE)
        departure = departure_in_utc(CHICAGO, datetime(2027, 11, 6, 22))
        self.assertEqual(self.etas(route, 50, departure)[-1].isoformat(), "2027-11-07T03:00:00-06:00")

    def test_the_departure_is_the_local_time_at_the_origin(self):
        winter = departure_in_utc(DENVER, datetime(2026, 12, 26, 8))
        summer = departure_in_utc(DENVER, datetime(2027, 7, 1, 8))
        phoenix = departure_in_utc((33.45, -112.07), datetime(2027, 7, 1, 8))  # no summer time
        self.assertEqual([t.hour for t in (winter, summer, phoenix)], [15, 14, 15])
