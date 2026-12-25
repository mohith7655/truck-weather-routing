"""The API endpoints: functions that receive a web request and return JSON."""

from rest_framework.decorators import api_view, throttle_classes
from rest_framework.response import Response

from .serializers import HeatmapSerializer, TripSerializer
from .services.heatmap import corridor_weather
from .services.places import search_places
from .services.trip import plan_trip

MIN_SEARCH_LENGTH = 3


@api_view(["GET"])
@throttle_classes([])  # no limit here, because a hosting service asks this all day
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


@api_view(["POST"])
def trip(request):
    """Compare truck routes for one trip and recommend the safest."""
    return Response(plan_trip(**_checked(TripSerializer, request)))


@api_view(["POST"])
def heatmap(request):
    """Get 48 hours of weather for the grid that came with a trip."""
    return Response(corridor_weather(**_checked(HeatmapSerializer, request)))


def _checked(serializer, request):
    """The data that was sent, or an answer with status 400 that says what is wrong."""
    form = serializer(data=request.data)
    form.is_valid(raise_exception=True)
    return form.validated_data
