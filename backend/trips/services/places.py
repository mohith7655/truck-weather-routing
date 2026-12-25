"""
Finds US places while the user types, using Photon.

Photon is a free search service built on OpenStreetMap data. It needs no key.
"""

from hashlib import sha256

from django.core.cache import cache

from .http_client import get_json

PHOTON_URL = "https://photon.komoot.io/api/"
MAX_RESULTS = 6
ONE_DAY = 24 * 60 * 60


def search_places(text):
    """Return the US places that best match the text, best match first."""
    text = " ".join(text.lower().split())
    # Places rarely change, so each search is remembered for a day.
    key = "places:" + sha256(text.encode()).hexdigest()
    return cache.get_or_set(key, lambda: find_places(text), ONE_DAY)


def find_places(text):
    """
    Look for cities first, because that is what most people type.

    Without this, "dall" finds alleys called "D Alley" before it finds Dallas.
    Text with a number in it is usually an address or a ZIP code, so that searches
    everything straight away. So does a name that matches no city.
    """
    has_number = any(character.isdigit() for character in text)
    found = [] if has_number else ask_photon(text, layer="city")
    return to_places(found or ask_photon(text))


def ask_photon(text, **filters):
    params = {"q": text, "countrycode": "US", "lang": "en", "limit": MAX_RESULTS, **filters}
    return get_json("Place search", PHOTON_URL, params)["features"]


def to_places(features):
    """
    Keep only what the app needs, and drop repeats of the same place.

    The name alone can't tell places apart: Ohio has three towns called Oakwood. The
    county can, so it is part of the check, and the page shows it to the user.
    """
    places = {}
    for feature in features:
        label = make_label(feature["properties"])
        # Photon writes "Tarrant County" for some places but only "Cuyahoga" for others.
        county = feature["properties"].get("county", "").removesuffix(" County")
        lon, lat = feature["geometry"]["coordinates"]  # Photon puts longitude first
        place = {"label": label, "county": county, "lat": lat, "lon": lon}
        places.setdefault((label, county), place)
    return list(places.values())


def make_label(details):
    """Build a readable name, such as "Dallas, Texas"."""
    name = details.get("name")
    address = f"{details.get('housenumber', '')} {details.get('street', '')}".strip()
    city = details.get("city")
    parts = [name, address, city if city != name else None, details.get("state")]
    return ", ".join(part for part in parts if part)
