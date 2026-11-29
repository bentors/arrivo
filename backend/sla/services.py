from datetime import date, datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from django.db.models import Min
from django.utils import timezone

from orders.models import EventType, Order
from sla.calendar import clock_status, compute_due_at
from sla.models import SlaPolicy, SlaStage, StageClock, StoreDayOff

DEFAULT_TARGETS: dict[SlaStage, int] = {SlaStage.HANDLING: 2, SlaStage.TRANSIT: 7}

# stage -> (start event, finish event)
_STAGE_EVENTS = {
    SlaStage.HANDLING: (EventType.PAID, EventType.SHIPPED),
    SlaStage.TRANSIT: (EventType.SHIPPED, EventType.DELIVERED),
}


def get_targets(store_id: UUID) -> dict[SlaStage, int]:
    stored = SlaPolicy.objects.filter(store_id=store_id).values_list(
        "stage", "target_business_days"
    )
    return {**DEFAULT_TARGETS, **{SlaStage(stage): days for stage, days in stored}}


def days_off_after(store_id: UUID, day: date) -> set[date]:
    return set(
        StoreDayOff.objects.filter(store_id=store_id, day__gt=day).values_list("day", flat=True)
    )


def recompute_clocks(order: Order, now: datetime | None = None) -> None:
    """Make the order's stage clocks match its timeline. Needs an active tenant context."""
    now = now or timezone.now()
    first: dict[str, datetime] = dict(
        order.events.values("type").annotate(at=Min("occurred_at")).values_list("type", "at")
    )
    canceled = EventType.CANCELED in first
    existing = {c.stage: c for c in StageClock.objects.filter(order=order)}
    targets: dict[SlaStage, int] | None = None
    tz = ZoneInfo(order.store.timezone)

    for stage, (start_type, finish_type) in _STAGE_EVENTS.items():
        clock = existing.get(stage)
        start = first.get(start_type)
        if start is None:
            if clock is not None:
                clock.delete()
            continue
        finish = first.get(finish_type)
        finished_at = max(finish, start) if finish is not None else None

        if clock is None:
            targets = targets or get_targets(order.store_id)
            clock = StageClock(
                organization_id=order.organization_id,
                order=order,
                stage=stage,
                target_business_days=targets[stage],
            )
            recompute_due = True
        else:
            recompute_due = clock.finished_at is None or clock.started_at != start
        if recompute_due:
            clock.due_at = compute_due_at(
                start,
                clock.target_business_days,
                tz,
                days_off_after(order.store_id, start.astimezone(tz).date()),
            )
        clock.started_at = start
        clock.finished_at = finished_at
        clock.status = clock_status(
            started_at=start,
            due_at=clock.due_at,
            finished_at=finished_at,
            canceled=canceled,
            now=now,
        )
        clock.save()
