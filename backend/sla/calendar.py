from collections.abc import Collection
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import holidays

from sla.models import ClockStatus

AT_RISK_RATIO = 0.8

_BR_HOLIDAYS = holidays.country_holidays("BR")


def is_business_day(day: date, days_off: Collection[date]) -> bool:
    return day.weekday() < 5 and day not in _BR_HOLIDAYS and day not in days_off


def compute_due_at(
    started_at: datetime, target: int, tz: ZoneInfo, days_off: Collection[date]
) -> datetime:
    """23:59:59 (store tz) of the Nth business day after the start day, which never counts."""
    day = started_at.astimezone(tz).date()
    remaining = target
    while remaining:
        day += timedelta(days=1)
        if is_business_day(day, days_off):
            remaining -= 1
    return datetime.combine(day, time(23, 59, 59), tzinfo=tz)


def clock_status(
    *,
    started_at: datetime,
    due_at: datetime,
    finished_at: datetime | None,
    canceled: bool,
    now: datetime,
) -> ClockStatus:
    if finished_at is not None:
        return ClockStatus.MET if finished_at <= due_at else ClockStatus.MISSED
    if canceled:
        return ClockStatus.CANCELED
    if now > due_at:
        return ClockStatus.BREACHED
    if now - started_at >= AT_RISK_RATIO * (due_at - started_at):
        return ClockStatus.AT_RISK
    return ClockStatus.ON_TRACK
