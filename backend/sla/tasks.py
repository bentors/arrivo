import logging

from celery import shared_task
from django.db import transaction
from django.utils import timezone

from accounts.models import Organization
from alerts.services import generate_notifications
from sla.services import update_open_statuses
from tenancy.context import tenant_context

logger = logging.getLogger(__name__)


@shared_task  # type: ignore[untyped-decorator]
def refresh_open_clocks() -> int:
    now = timezone.now()
    count = 0
    for org_id in Organization.objects.values_list("id", flat=True):
        try:
            with tenant_context(org_id):
                count += update_open_statuses(now)
                try:
                    with transaction.atomic():
                        generate_notifications(now)
                except Exception:
                    logger.exception("alert generation failed for org %s", org_id)
        except Exception:
            logger.exception("clock refresh failed for org %s", org_id)
    return count
