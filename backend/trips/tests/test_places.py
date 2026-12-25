from unittest.mock import patch

import requests
from django.core.cache import cache
from django.test import SimpleTestCase

GET = "trips.services.http_client.requests.get"

DALLAS = {
    "geometry": {"coordinates": [-96.797, 32.776]},
    "properties": {"name": "Dallas", "county": "Dallas County", "state": "Texas"},
}
WHITE_HOUSE = {
    "geometry": {"coordinates": [-77.037, 38.898]},
    "properties": {
        "name": "White House",
        "housenumber": "1600",
        "street": "Pennsylvania Avenue Northwest",
        "city": "Washington",
        "state": "District of Columbia",
    },
}


class PlaceSearchTests(SimpleTestCase):
    """Photon is replaced by a stand-in, so these tests never use the internet."""

    def setUp(self):
        cache.clear()
        patcher = patch(GET)
        self.get = patcher.start()
        self.addCleanup(patcher.stop)

    def photon_answers(self, *answers):
        """Each answer is the list of places Photon returns for one question."""
        self.get.return_value.json.side_effect = [{"features": list(a)} for a in answers]

    def search(self, text):
        return self.client.get("/api/places/", {"q": text})

    def questions(self):
        """The search options sent to Photon, one entry per question."""
        return [call.kwargs["params"] for call in self.get.call_args_list]

    def test_returns_a_label_a_county_and_a_position(self):
        self.photon_answers([DALLAS])
        self.assertEqual(
            self.search("dall").json(),
            [{"label": "Dallas, Texas", "county": "Dallas", "lat": 32.776, "lon": -96.797}],
        )

    def test_a_city_is_not_named_twice_in_its_label(self):
        springfield = {
            "geometry": {"coordinates": [-72.589, 42.102]},
            "properties": {"name": "Springfield", "city": "Springfield", "state": "Massachusetts"},
        }
        self.photon_answers([springfield])
        self.assertEqual(self.search("springfield").json()[0]["label"], "Springfield, Massachusetts")

    def test_only_asks_for_places_in_the_us(self):
        self.photon_answers([DALLAS])
        self.search("dall")
        self.assertEqual(self.questions()[0]["countrycode"], "US")

    def test_a_name_searches_cities_first(self):
        self.photon_answers([DALLAS])
        self.search("dall")
        self.assertEqual([q.get("layer") for q in self.questions()], ["city"])

    def test_a_name_that_matches_no_city_searches_everything(self):
        self.photon_answers([], [WHITE_HOUSE])
        response = self.search("white house")
        self.assertEqual([q.get("layer") for q in self.questions()], ["city", None])
        self.assertEqual(len(response.json()), 1)

    def test_text_with_a_number_searches_everything_straight_away(self):
        self.photon_answers([WHITE_HOUSE])
        response = self.search("1600 pennsylvania ave")
        self.assertEqual([q.get("layer") for q in self.questions()], [None])
        self.assertEqual(
            response.json()[0]["label"],
            "White House, 1600 Pennsylvania Avenue Northwest, Washington, District of Columbia",
        )

    def test_the_same_place_is_shown_once(self):
        self.photon_answers([DALLAS, DALLAS])
        self.assertEqual(len(self.search("dall").json()), 1)

    def test_towns_that_share_a_name_are_all_shown_with_their_county(self):
        oakwoods = [
            {
                "geometry": {"coordinates": [lon, lat]},
                "properties": {"name": "Oakwood", "county": county, "state": "Ohio"},
            }
            for county, lon, lat in [("Cuyahoga", -81.51, 41.37), ("Montgomery", -84.17, 39.73)]
        ]
        self.photon_answers(oakwoods)
        places = self.search("oakwood ohio").json()
        self.assertEqual([place["label"] for place in places], ["Oakwood, Ohio"] * 2)
        self.assertEqual([place["county"] for place in places], ["Cuyahoga", "Montgomery"])

    def test_the_same_search_is_only_sent_once(self):
        self.photon_answers([DALLAS])
        first = self.search("Dallas  TX").json()
        second = self.search("dallas tx").json()
        self.assertEqual(first, second)
        self.assertEqual(self.get.call_count, 1)

    def test_different_searches_get_their_own_answers(self):
        self.photon_answers([DALLAS], [WHITE_HOUSE])
        self.assertNotEqual(self.search("dallas").json(), self.search("white house").json())

    def test_three_letters_are_enough_to_search(self):
        self.photon_answers([DALLAS])
        self.assertEqual(len(self.search("dal").json()), 1)

    def test_fewer_than_three_letters_asks_nothing(self):
        for text in ("", "da", "  da  "):
            with self.subTest(text=text):
                self.assertEqual(self.search(text).json(), [])
        self.get.assert_not_called()

    def test_waits_at_most_ten_seconds_for_photon(self):
        self.photon_answers([DALLAS])
        self.search("dall")
        self.assertLessEqual(self.get.call_args.kwargs["timeout"], 10)

    def test_an_error_status_from_photon_gives_a_clear_message(self):
        self.get.return_value.raise_for_status.side_effect = requests.HTTPError
        with self.assertLogs("trips.services.http_client", "WARNING"):
            response = self.search("dall")
        self.assertEqual(response.status_code, 503)

    def test_a_failure_gives_a_clear_message_and_is_not_remembered(self):
        self.get.side_effect = requests.Timeout
        with self.assertLogs("trips.services.http_client", "WARNING"):
            response = self.search("dall")
        self.assertEqual(response.status_code, 503)
        self.assertIn("not answering", response.json()["detail"])

        self.get.side_effect = None
        self.photon_answers([DALLAS])
        self.assertEqual(self.search("dall").status_code, 200)
