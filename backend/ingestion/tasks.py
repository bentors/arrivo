from datetime import timedelta
from uuid import UUID

from celery import shared_task
from django.utils import timezone

from accounts.models import Organization
from ingestion.models import InboundEvent, Status
from orders.services import apply_event
from sla.services import recompute_clocks
from tenancy.context import tenant_context

RETENTION_DAYS = 90
PENDING_GRACE = timedelta(minutes=5)
PENDING_MAX_AGE = timedelta(hours=24)


@shared_task  # type: ignore[untyped-decorator]
def process_inbound_event(org_id: str, event_id: int) -> None:
    with tenant_context(UUID(org_id)):
        event = InboundEvent.objects.select_for_update().filter(id=event_id).first()
        if event is None or event.status != Status.PENDING:
            return
        order_event = apply_event(event)
        recompute_clocks(order_event.order)
        event.status = Status.PROCESSED
        event.processed_at = timezone.now()
        event.save(update_fields=["status", "processed_at"])


@shared_task  # type: ignore[untyped-decorator]
def requeue_pending_events() -> int:
    now = timezone.now()
    cutoff = now - PENDING_GRACE
    expired = now - PENDING_MAX_AGE
    count = 0
    for org_id in Organization.objects.values_list("id", flat=True):
        with tenant_context(org_id):
            # An event still pending after PENDING_MAX_AGE keeps failing: reject it
            # so it shows up in the dashboard and falls under the 90-day purge,
            # instead of staying pending forever.
            InboundEvent.objects.filter(status=Status.PENDING, received_at__lt=expired).update(
                status=Status.REJECTED, error="processing: failed", processed_at=now
            )
            ids = list(
                InboundEvent.objects.filter(
                    status=Status.PENDING, received_at__lt=cutoff, received_at__gte=expired
                ).values_list("id", flat=True)
            )
        for event_id in ids:
            process_inbound_event.delay(str(org_id), event_id)
        count += len(ids)
    return count


@shared_task  # type: ignore[untyped-decorator]
def purge_old_events() -> int:
    cutoff = timezone.now() - timedelta(days=RETENTION_DAYS)
    count = 0
    for org_id in Organization.objects.values_list("id", flat=True):
        with tenant_context(org_id):
            # ponytail: single delete per org; batch it if a store exceeds ~100k events/90 days
            deleted, _ = InboundEvent.objects.filter(
                status__in=[Status.PROCESSED, Status.REJECTED], received_at__lt=cutoff
            ).delete()
        count += deleted
    return count
