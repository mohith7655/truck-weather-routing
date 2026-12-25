"""Checks what the page sends before the app uses it."""

from datetime import UTC, datetime, timedelta

from rest_framework import serializers

from .services.checkpoints import departure_in_utc
from .services.geometry import miles_between
from .services.heatmap import MAX_POINTS

MAX_LOAD_LB = 80_000


class PlaceSerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lon = serializers.FloatField(min_value=-180, max_value=180)

    def validate(self, place):
        return place["lat"], place["lon"]


class TripSerializer(serializers.Serializer):
    origin = PlaceSerializer()
    destination = PlaceSerializer()
    # The local time at the origin, such as 2026-12-26T08:00
    departure = serializers.DateTimeField(default_timezone=None)
    load_lb = serializers.FloatField(min_value=0, max_value=MAX_LOAD_LB)
    interval_miles = serializers.ChoiceField(choices=[10, 25, 50])

    def validate(self, trip):
        if miles_between(trip["origin"], trip["destination"]) < 1:
            raise serializers.ValidationError("The origin and destination are the same place.")
        trip["departure"] = departure_in_utc(trip["origin"], trip["departure"])
        # Allow the past hour, so that "leave now" works.
        if trip["departure"] < datetime.now(UTC) - timedelta(hours=1):
            raise serializers.ValidationError(
                "The departure is in the past. Enter the local time at the origin."
            )
        return trip


class HeatmapSerializer(serializers.Serializer):
    points = PlaceSerializer(many=True, max_length=MAX_POINTS)
    start = serializers.DateTimeField()
