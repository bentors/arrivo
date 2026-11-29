from celery import shared_task
from django.utils import timezone

from accounts.models import Organization
from sla.services import update_open_statuses
from tenancy.context import tenant_context


@shared_task  # type: ignore[untyped-decorator]
def refresh_open_clocks() -> int:
    now = timezone.now()
    count = 0
    for org_id in Organization.objects.values_list("id", flat=True):
        with tenant_context(org_id):
            count += update_open_statuses(now)
    return count
