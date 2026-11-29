from rest_framework import serializers

from sla.models import StoreDayOff


class SlaPolicySerializer(serializers.Serializer[dict[str, int]]):
    handling = serializers.IntegerField(min_value=1, max_value=60)
    transit = serializers.IntegerField(min_value=1, max_value=60)


class StoreDayOffSerializer(serializers.ModelSerializer[StoreDayOff]):
    reason = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")

    class Meta:
        model = StoreDayOff
        fields = ["id", "day", "reason"]
        read_only_fields = ["id"]
