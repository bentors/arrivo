from rest_framework import serializers

from orders.models import Order, OrderEvent, Stage
from sla.models import ClockStatus, StageClock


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


class OrderEventSerializer(serializers.ModelSerializer[OrderEvent]):
    class Meta:
        model = OrderEvent
        fields = ["type", "occurred_at"]
        read_only_fields = fields


class StageClockSerializer(serializers.ModelSerializer[StageClock]):
    class Meta:
        model = StageClock
        fields = ["stage", "target_business_days", "started_at", "due_at", "finished_at", "status"]
        read_only_fields = fields


class OrderDetailSerializer(serializers.ModelSerializer[Order]):
    events = OrderEventSerializer(many=True, read_only=True)
    clocks = StageClockSerializer(many=True, read_only=True)

    class Meta:
        model = Order
        fields = [
            "id",
            "external_id",
            "placed_at",
            "current_stage",
            "tracking_code",
            "events",
            "clocks",
        ]
        read_only_fields = fields


class WeeklyBucketSerializer(serializers.Serializer[dict[str, object]]):
    week_start = serializers.DateField()
    met = serializers.IntegerField()
    missed = serializers.IntegerField()


class StageAverageSerializer(serializers.Serializer[dict[str, object]]):
    handling = serializers.FloatField(allow_null=True)
    transit = serializers.FloatField(allow_null=True)


class OverviewSerializer(serializers.Serializer[dict[str, object]]):
    late = serializers.IntegerField()
    at_risk = serializers.IntegerField()
    weekly = WeeklyBucketSerializer(many=True)
    stage_avg_seconds = StageAverageSerializer()
    rejected_last_7d = serializers.IntegerField()
