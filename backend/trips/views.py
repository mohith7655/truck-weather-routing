"""The API endpoints: functions that receive a web request and return JSON."""

from rest_framework.decorators import api_view
from rest_framework.response import Response


@api_view(["GET"])
def health(request):
    """Let the React app check that Django is running."""
    return Response({"status": "ok"})
