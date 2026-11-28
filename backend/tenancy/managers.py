from typing import Any

from django.db import models

from .context import NoTenantContext, current_org_id


class TenantManager(models.Manager[Any]):
    def get_queryset(self) -> models.QuerySet[Any]:
        org_id = current_org_id()
        if org_id is None:
            raise NoTenantContext("no active tenant context")
        return super().get_queryset().filter(organization_id=org_id)
