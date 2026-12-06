import logging

from celery import shared_task
from django.utils import timezone

from accounts.models import Organization
from alerts.services import send_store_alerts
from stores.models import Store
from tenancy.context import tenant_context

logger = logging.getLogger(__name__)


@shared_task  # type: ignore[untyped-decorator]
def send_alert_emails() -> int:
    now = timezone.now()
    total = 0
    for org_id in Organization.objects.values_list("id", flat=True):
        with tenant_context(org_id):
            store_ids = list(
                Store.objects.filter(orders__notifications__emailed_at__isnull=True)
                .values_list("id", flat=True)
                .distinct()
            )
        # One tenant_context (one transaction) per store: each commits and unlocks alone.
        for store_id in store_ids:
            try:
                with tenant_context(org_id):
                    total += send_store_alerts(Store.objects.get(id=store_id), now)
            except Exception:
                logger.exception("alert email failed for store %s", store_id)
    return total
