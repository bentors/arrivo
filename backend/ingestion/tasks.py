from uuid import UUID

from celery import shared_task
from django.utils import timezone

from ingestion.models import InboundEvent, Status
from orders.services import apply_event
from tenancy.context import tenant_context


@shared_task  # type: ignore[untyped-decorator]
def process_inbound_event(org_id: str, event_id: int) -> None:
    with tenant_context(UUID(org_id)):
        event = InboundEvent.objects.select_for_update().filter(id=event_id).first()
        if event is None or event.status != Status.PENDING:
            return
        apply_event(event)
        event.status = Status.PROCESSED
        event.processed_at = timezone.now()
        event.save(update_fields=["status", "processed_at"])
