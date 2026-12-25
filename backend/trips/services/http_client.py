"""The one place where this app calls other web services."""

import logging

import requests
from rest_framework.exceptions import APIException

TIME_LIMIT_SECONDS = 10
HEADERS = {"User-Agent": "route-weather-demo/1.0"}

logger = logging.getLogger(__name__)


class ServiceUnavailable(APIException):
    """
    Another web service failed.

    Django REST Framework turns this error into an answer with status 503 and the
    message as JSON, so the page can show it to the user.
    """

    status_code = 503


def get_json(service_name, url, params):
    """Ask another web service for something and return its JSON answer."""
    try:
        response = requests.get(url, params=params, headers=HEADERS, timeout=TIME_LIMIT_SECONDS)
        response.raise_for_status()
        return response.json()
    except requests.RequestException as error:
        # The full error text can contain the web address with an API key in it,
        # so only the kind of error is written to the log.
        logger.warning("%s failed: %s", service_name, type(error).__name__)
        raise ServiceUnavailable(
            f"{service_name} is not answering right now. Please try again in a moment."
        ) from error
