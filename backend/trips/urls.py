"""Web addresses for the trips app. All of them start with /api/."""

from django.urls import path

from . import views

urlpatterns = [
    path("health/", views.health),
    path("places/", views.places),
    path("trip/", views.trip),
    path("heatmap/", views.heatmap),
]
