"""The one place where this app calls other web services."""

import logging

import requests
from rest_framework.exceptions import APIException

TIME_LIMIT_SECONDS = 10  # most services answer much faster

# One shared session keeps its connections open, so only the first request to a service has
# to wait for a new secure connection.
session = requests.Session()
session.headers["User-Agent"] = "route-weather-demo/1.0"

logger = logging.getLogger(__name__)


class ServiceUnavailable(APIException):
    """
    Another web service failed.

    Django REST Framework turns this error into an answer with status 503 and the
    message as JSON, so the page can show it to the user.
    """

    status_code = 503


class RequestRefused(ServiceUnavailable):
    """The service did answer, but said no, for example because it found no route."""

    def __init__(self, message, answer):
        super().__init__(message)
        self.answer = answer


class TooManyRequests(ServiceUnavailable):
    """The service's limit is reached. A later request will work again."""


def get_json(service_name, url, params, time_limit=TIME_LIMIT_SECONDS):
    """Ask another web service for something and return its JSON answer."""
    not_answering = f"{service_name} is not answering right now. Please try again in a moment."
    try:
        response = session.get(url, params=params, timeout=time_limit)
        if response.status_code == 400:
            logger.warning("%s refused the request", service_name)
            raise RequestRefused(not_answering, response.json())
        if response.status_code == 429:
            logger.warning("%s: too many requests", service_name)
            when = _when_to_try_again(response.text)
            raise TooManyRequests(f"{service_name} has reached its limit. Please try again {when}.")
        response.raise_for_status()
        return response.json()
    except requests.RequestException as error:
        # The full error text can contain the web address with an API key in it,
        # so only the kind of error is written to the log.
        logger.warning("%s failed: %s", service_name, type(error).__name__)
        raise ServiceUnavailable(not_answering) from error


def _when_to_try_again(answer):
    """The weather service says which of its limits is reached. The other services don't."""
    if "Daily" in answer:
        return "tomorrow"
    if "Hourly" in answer:
        return "in an hour"
    return "in a minute"
