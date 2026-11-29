from typing import Any

from rest_framework import serializers
from rest_framework.exceptions import ErrorDetail

from ingestion.models import InboundEvent, Status
from orders.models import EventType


class OrderSerializer(serializers.Serializer[Any]):
    external_id = serializers.CharField(max_length=100)
    placed_at = serializers.DateTimeField()
    tracking_code = serializers.CharField(
        max_length=64, required=False, allow_null=True, default=None
    )


class EventSerializer(serializers.Serializer[Any]):
    """Allowlist of stored fields: anything else in the body is dropped."""

    event_id = serializers.CharField(max_length=100)
    type = serializers.ChoiceField(choices=EventType.choices)
    occurred_at = serializers.DateTimeField()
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
