from rest_framework import serializers


class RouteRequestSerializer(serializers.Serializer):
    start = serializers.CharField(
        max_length=200, help_text='"City, ST", "lat,lng" or a US address')
    finish = serializers.CharField(max_length=200)
    charge_initial_tank = serializers.BooleanField(
        required=False, default=True,
        help_text="Charge for the first tank (default) or assume it starts full and paid for.")
