from zoneinfo import available_timezones

from rest_framework import serializers

from stores.models import Store

TIMEZONES = frozenset(available_timezones())


class StoreSerializer(serializers.ModelSerializer[Store]):
    class Meta:
        model = Store
        fields = ["id", "name", "timezone", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate_timezone(self, value: str) -> str:
        if value not in TIMEZONES:
            raise serializers.ValidationError("Unknown timezone.")
        return value
