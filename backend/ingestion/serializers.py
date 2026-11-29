from typing import Any

from django.utils.dateparse import parse_datetime
from rest_framework import serializers
from rest_framework.exceptions import ErrorDetail

from ingestion.models import InboundEvent, Status
from orders.models import EventType


class AwareDateTimeField(serializers.DateTimeField):
    """ISO 8601 with a UTC offset: DRF would silently make a naive value aware."""

    default_error_messages = {"naive_datetime": "Timestamp must include a UTC offset."}

    def to_internal_value(self, value: Any) -> Any:
        if isinstance(value, str):
            try:
                parsed = parse_datetime(value)
            except ValueError:
                parsed = None  # let DRF report the usual "invalid"
            if parsed is not None and parsed.tzinfo is None:
                self.fail("naive_datetime")
        return super().to_internal_value(value)


class OrderSerializer(serializers.Serializer[Any]):
    external_id = serializers.CharField(max_length=100)
    placed_at = AwareDateTimeField()
    tracking_code = serializers.CharField(
        max_length=64, required=False, allow_null=True, default=None
    )


class EventSerializer(serializers.Serializer[Any]):
    """Allowlist of stored fields: anything else in the body is dropped."""

    event_id = serializers.CharField(max_length=100)
    type = serializers.ChoiceField(choices=EventType.choices)
    occurred_at = AwareDateTimeField()
    order = OrderSerializer()


class ReceiptSerializer(serializers.Serializer[Any]):
    id = serializers.IntegerField()
    status = serializers.ChoiceField(choices=Status.choices)
    error = serializers.CharField(allow_null=True)


class RejectedEventSerializer(serializers.ModelSerializer[InboundEvent]):
    class Meta:
        model = InboundEvent
        fields = ["id", "external_event_id", "event_type", "error", "received_at"]
        read_only_fields = fields


def _codes(errors: Any, path: str) -> list[tuple[str, str]]:
    if isinstance(errors, dict):
        return [c for k, v in errors.items() for c in _codes(v, f"{path}.{k}" if path else str(k))]
    if isinstance(errors, list):
        return [c for item in errors for c in _codes(item, path)]
    code = (errors.code if isinstance(errors, ErrorDetail) else None) or "invalid"
    return [(path, code)]


def error_codes(errors: dict[str, Any]) -> str:
    """Flatten DRF errors to "field: code; ..." without echoing any input value."""
    return "; ".join(f"{p}: {c}" for p, c in sorted(_codes(errors, "")))
