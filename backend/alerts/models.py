from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models import Q

from accounts.models import Organization
from orders.models import Order
from sla.models import SlaStage
from stores.models import Store
from tenancy.managers import TenantManager


class AlertLevel(models.TextChoices):
    AT_RISK = "at_risk"
    BREACHED = "breached"


class AlertSetting(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="+")
    store = models.OneToOneField(Store, on_delete=models.PROTECT, related_name="alert_setting")
    recipients = ArrayField(models.EmailField(max_length=254), default=list)
    notify_at_risk = models.BooleanField(default=True)
    notify_breached = models.BooleanField(default=True)

    objects = TenantManager()

    def __str__(self) -> str:
        return str(self.store_id)


class Notification(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="+")
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="notifications")
    stage = models.CharField(max_length=16, choices=SlaStage.choices)
    level = models.CharField(max_length=16, choices=AlertLevel.choices)
    created_at = models.DateTimeField(auto_now_add=True)
    emailed_at = models.DateTimeField(null=True)

    objects = TenantManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["order", "stage", "level"], name="alerts_notification_once"
            )
        ]
        indexes = [
            models.Index(
                fields=["organization", "created_at"],
                name="alerts_notification_unsent",
                condition=Q(emailed_at__isnull=True),
            )
        ]

    def __str__(self) -> str:
        return f"{self.order_id}:{self.stage}:{self.level}"
