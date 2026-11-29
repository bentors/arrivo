from django.db import models
from django.db.models import Q

from accounts.models import Organization
from stores.models import Store
from tenancy.managers import TenantManager


class Source(models.TextChoices):
    API = "api"
    NUVEMSHOP = "nuvemshop"
    MELHORENVIO = "melhorenvio"


class Status(models.TextChoices):
    PENDING = "pending"
    PROCESSED = "processed"
    REJECTED = "rejected"


class InboundEvent(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="+")
    store = models.ForeignKey(Store, on_delete=models.PROTECT, related_name="inbound_events")
    source = models.CharField(max_length=16, choices=Source.choices)
    external_event_id = models.CharField(max_length=100)
    # Blank and null for rejected events: those may be the invalid fields.
    event_type = models.CharField(max_length=32, blank=True, default="")
    occurred_at = models.DateTimeField(null=True)
    payload = models.JSONField(default=dict)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    error = models.TextField(null=True)  # noqa: DJ001 - null means no error
    received_at = models.DateTimeField(auto_now_add=True)
    processed_at = models.DateTimeField(null=True)

    objects = TenantManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["store", "source", "external_event_id"],
                name="ingestion_inboundevent_dedup_uniq",
            ),
            models.UniqueConstraint(
                fields=["id", "organization"], name="ingestion_inboundevent_id_org_uniq"
            ),
        ]
        indexes = [
            models.Index(
                fields=["received_at"],
                condition=Q(status="pending"),
                name="ingestion_inbound_pending_idx",
            )
        ]

    def __str__(self) -> str:
        return f"{self.source}:{self.external_event_id}"
