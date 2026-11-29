from rest_framework import serializers


class SlaPolicySerializer(serializers.Serializer[dict[str, int]]):
    handling = serializers.IntegerField(min_value=1, max_value=60)
    transit = serializers.IntegerField(min_value=1, max_value=60)
