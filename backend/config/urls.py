"""The project's main list of web addresses."""

from django.urls import include, path

urlpatterns = [
    path("api/", include("trips.urls")),
]
