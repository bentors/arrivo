from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from django.db.models import Avg, Count, F, Q
from django.db.models.functions import TruncWeek

from ingestion.models import InboundEvent, Status
from sla.models import ClockStatus, StageClock
from stores.models import Store

WEEKS = 12


def store_overview(store: Store, now: datetime) -> dict[str, Any]:
    """Dashboard numbers for a store. Needs an active tenant context."""
    tz = ZoneInfo(store.timezone)
    clocks = StageClock.objects.filter(order__store=store)
    open_clocks = clocks.filter(finished_at__isnull=True).exclude(status=ClockStatus.CANCELED)

    def orders_in(status: str) -> int:
        return open_clocks.filter(status=status).values("order").distinct().count()

    local = now.astimezone(tz).date()
    first = local - timedelta(days=local.weekday() + 7 * (WEEKS - 1))
    rows = (
        clocks.filter(finished_at__gte=datetime.combine(first, time.min, tz))
        .annotate(week=TruncWeek("finished_at", tzinfo=tz))
        .values("week")
        .annotate(
            met=Count("pk", filter=Q(status=ClockStatus.MET)),
            missed=Count("pk", filter=Q(status=ClockStatus.MISSED)),
        )
    )
    by_week: dict[date, Any] = {r["week"].astimezone(tz).date(): r for r in rows}
    weekly = []
    for i in range(WEEKS):
        start = first + timedelta(weeks=i)
        r = by_week.get(start)
        weekly.append(
            {"week_start": start, "met": r["met"] if r else 0, "missed": r["missed"] if r else 0}
        )

    avgs = dict(
        clocks.filter(
            status__in=[ClockStatus.MET, ClockStatus.MISSED],
            finished_at__gte=now - timedelta(days=30),
        )
        .values_list("stage")
        .annotate(avg=Avg(F("finished_at") - F("started_at")))
    )
    return {
        "late": orders_in(ClockStatus.BREACHED),
        "at_risk": orders_in(ClockStatus.AT_RISK),
        "weekly": weekly,
        "stage_avg_seconds": {
            s: avgs[s].total_seconds() if s in avgs else None for s in ("handling", "transit")
        },
        "rejected_last_7d": InboundEvent.objects.filter(
            store=store, status=Status.REJECTED, received_at__gte=now - timedelta(days=7)
        ).count(),
    }
