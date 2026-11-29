from django.db import models
from django.db.models import Q

from accounts.models import Organization
from orders.models import Order
from stores.models import Store
from tenancy.managers import TenantManager


class SlaStage(models.TextChoices):
    HANDLING = "handling"
    TRANSIT = "transit"


class ClockStatus(models.TextChoices):
    ON_TRACK = "on_track"
    AT_RISK = "at_risk"
    BREACHED = "breached"
    MET = "met"
    MISSED = "missed"
    CANCELED = "canceled"


class SlaPolicy(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="+")
    store = models.ForeignKey(Store, on_delete=models.PROTECT, related_name="sla_policies")
    stage = models.CharField(max_length=16, choices=SlaStage.choices)
    target_business_days = models.PositiveSmallIntegerField()
    updated_at = models.DateTimeField(auto_now=True)

    objects = TenantManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["store", "stage"], name="sla_policy_store_stage_uniq"),
            models.CheckConstraint(
                condition=Q(target_business_days__gt=0), name="sla_policy_target_positive"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.store_id}:{self.stage}"


class StoreDayOff(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="+")
    store = models.ForeignKey(Store, on_delete=models.PROTECT, related_name="days_off")
    day = models.DateField()
    reason = models.CharField(max_length=120, blank=True)

    objects = TenantManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["store", "day"], name="sla_dayoff_store_day_uniq")
        ]

    def __str__(self) -> str:
        return str(self.day)


class StageClock(models.Model):
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="+")
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="clocks")
    stage = models.CharField(max_length=16, choices=SlaStage.choices)
    target_business_days = models.PositiveSmallIntegerField()
    started_at = models.DateTimeField()
    due_at = models.DateTimeField()
    finished_at = models.DateTimeField(null=True)
    status = models.CharField(max_length=16, choices=ClockStatus.choices)

    objects = TenantManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["order", "stage"], name="sla_clock_order_stage_uniq")
        ]
        indexes = [
            models.Index(
                fields=["due_at"],
                name="sla_clock_open_due_idx",
                condition=Q(finished_at__isnull=True) & ~Q(status="canceled"),
            )
        ]

    def __str__(self) -> str:
        return f"{self.order_id}:{self.stage}"
