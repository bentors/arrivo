from django.db import models

from accounts.models import Organization
from ingestion.models import InboundEvent
from stores.models import Store
from tenancy.managers import TenantManager


class EventType(models.TextChoices):
    CREATED = "order.created"
    PAID = "order.paid"
    SHIPPED = "order.shipped"
    DELIVERED = "order.delivered"
    CANCELED = "order.canceled"


class Stage(models.TextChoices):
    PLACED = "placed"
    PAID = "paid"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    CANCELED = "canceled"


class Order(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="+")
    store = models.ForeignKey(Store, on_delete=models.PROTECT, related_name="orders")
    external_id = models.CharField(max_length=100)
    current_stage = models.CharField(max_length=16, choices=Stage.choices)
    placed_at = models.DateTimeField()
    tracking_code = models.CharField(max_length=64, null=True)  # noqa: DJ001 - null means unknown
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = TenantManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["store", "external_id"], name="orders_order_store_external_uniq"
            ),
            models.UniqueConstraint(fields=["id", "organization"], name="orders_order_id_org_uniq"),
        ]
        indexes = [
            models.Index(fields=["store", "current_stage"], name="orders_order_stage_idx"),
            models.Index(fields=["store", "tracking_code"], name="orders_order_tracking_idx"),
        ]

    def __str__(self) -> str:
        return self.external_id


class OrderEvent(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="+")
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="events")
    type = models.CharField(max_length=32, choices=EventType.choices)
    occurred_at = models.DateTimeField()
    inbound_event = models.ForeignKey(
        InboundEvent, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    objects = TenantManager()

    class Meta:
        indexes = [models.Index(fields=["order", "occurred_at"], name="orders_event_timeline_idx")]

    def __str__(self) -> str:
        return self.type
