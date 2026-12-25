"""The API endpoints: functions that receive a web request and return JSON."""

from rest_framework.decorators import api_view
from rest_framework.response import Response

from .services.places import search_places

MIN_SEARCH_LENGTH = 3


@api_view(["GET"])
def health(request):
    """Tell a hosting service that Django is running."""
    return Response({"status": "ok"})


@api_view(["GET"])
def places(request):
    """Suggest US places for the text typed so far, as in /api/places/?q=dall"""
    text = request.query_params.get("q", "").strip()
    if len(text) < MIN_SEARCH_LENGTH:
        return Response([])
    return Response(search_places(text))
