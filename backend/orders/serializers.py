from rest_framework import serializers

from orders.models import Order, Stage
from sla.models import ClockStatus


class OrderFilterSerializer(serializers.Serializer[dict[str, object]]):
    stage = serializers.ChoiceField(choices=Stage.choices, required=False)
    sla_status = serializers.ChoiceField(choices=ClockStatus.choices, required=False)
    placed_from = serializers.DateField(required=False)
    placed_to = serializers.DateField(required=False)


class OrderListSerializer(serializers.ModelSerializer[Order]):
    sla_status = serializers.ChoiceField(choices=ClockStatus.choices, allow_null=True)

    class Meta:
        model = Order
        fields = ["id", "external_id", "placed_at", "current_stage", "sla_status", "tracking_code"]
        read_only_fields = fields
