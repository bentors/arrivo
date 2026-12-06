from collections.abc import Iterable

from django.db.models import Max
from django.utils.dateparse import parse_datetime

from ingestion.models import InboundEvent
from orders.models import EventType, Order, OrderEvent, Stage

_RANK = {
    EventType.CREATED: Stage.PLACED,
    EventType.PAID: Stage.PAID,
    EventType.SHIPPED: Stage.SHIPPED,
    EventType.DELIVERED: Stage.DELIVERED,
}
_ORDER = [Stage.PLACED, Stage.PAID, Stage.SHIPPED, Stage.DELIVERED]


def derive_stage(types: Iterable[str]) -> Stage:
    """Canceled if ever canceled, else the furthest stage seen, so order never regresses."""
    seen = set(types)
    if EventType.CANCELED in seen:
        return Stage.CANCELED
    stages = [_RANK[EventType(t)] for t in seen]
    return max(stages, key=_ORDER.index, default=Stage.PLACED)


def apply_event(event: InboundEvent) -> OrderEvent:
    """Add the event to its order's timeline. Needs an active tenant context."""
    data = event.payload["order"]
    placed_at = parse_datetime(data["placed_at"])
    if placed_at is None or event.occurred_at is None:
        raise ValueError("inbound event has no usable timestamps")
    Order.objects.get_or_create(
        store_id=event.store_id,
        external_id=data["external_id"],
        defaults={
            "organization_id": event.organization_id,
            "placed_at": placed_at,
            "current_stage": Stage.PLACED,
            "tracking_code": data.get("tracking_code"),
        },
    )
    # no_key: the key never changes here, and FOR NO KEY UPDATE does not conflict with the
    # key-share lock alert inserts take via the notification FK (that conflict deadlocked).
    order = Order.objects.select_for_update(no_key=True).get(
        store_id=event.store_id, external_id=data["external_id"]
    )
    order_event: OrderEvent = OrderEvent.objects.create(
        organization_id=event.organization_id,
        order=order,
        type=event.event_type,
        occurred_at=event.occurred_at,
        inbound_event=event,
    )
    if data.get("tracking_code") is not None:
        # event time, not processing order: an older event must not override a newer code
        latest = order.events.exclude(pk=order_event.pk).aggregate(m=Max("occurred_at"))["m"]
        if latest is None or event.occurred_at >= latest:
            order.tracking_code = data["tracking_code"]
    order.current_stage = derive_stage(order.events.values_list("type", flat=True))
    order.save()
    return order_event
