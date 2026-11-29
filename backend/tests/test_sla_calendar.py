from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from sla.calendar import clock_status, compute_due_at
from sla.models import ClockStatus

SP = ZoneInfo("America/Sao_Paulo")
MANAUS = ZoneInfo("America/Manaus")


@pytest.mark.parametrize(
    ("started_at", "target", "tz", "days_off", "expected"),
    [
        (
            datetime(2026, 12, 7, 23, 0, tzinfo=SP),
            2,
            SP,
            set(),
            datetime(2026, 12, 9, 23, 59, 59, tzinfo=SP),
        ),
        (
            datetime(2026, 12, 12, 10, 0, tzinfo=SP),
            2,
            SP,
            set(),
            datetime(2026, 12, 15, 23, 59, 59, tzinfo=SP),
        ),
        (
            datetime(2026, 12, 24, 10, 0, tzinfo=SP),
            1,
            SP,
            set(),
            datetime(2026, 12, 28, 23, 59, 59, tzinfo=SP),
        ),
        (
            datetime(2026, 12, 25, 10, 0, tzinfo=SP),
            1,
            SP,
            set(),
            datetime(2026, 12, 28, 23, 59, 59, tzinfo=SP),
        ),
        (
            datetime(2026, 12, 31, 10, 0, tzinfo=SP),
            1,
            SP,
            set(),
            datetime(2027, 1, 4, 23, 59, 59, tzinfo=SP),
        ),
        (
            datetime(2026, 12, 7, 10, 0, tzinfo=SP),
            2,
            SP,
            {date(2026, 12, 8)},
            datetime(2026, 12, 10, 23, 59, 59, tzinfo=SP),
        ),
        (
            datetime(2026, 12, 8, 1, 30, tzinfo=UTC),
            1,
            SP,
            set(),
            datetime(2026, 12, 9, 2, 59, 59, tzinfo=UTC),
        ),
        (
            datetime(2026, 12, 8, 3, 30, tzinfo=UTC),
            1,
            MANAUS,
            set(),
            datetime(2026, 12, 8, 23, 59, 59, tzinfo=MANAUS),
        ),
    ],
    ids=[
        "mon_late",
        "saturday",
        "christmas",
        "starts_on_holiday",
        "new_year",
        "day_off",
        "tz_boundary",
        "other_tz",
    ],
)
def test_compute_due_at(started_at, target, tz, days_off, expected):
    due = compute_due_at(started_at, target, tz, days_off)
    assert due == expected
    assert due.astimezone(tz).time().isoformat() == "23:59:59"


T = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
DUE = T + timedelta(hours=100)
H = timedelta(hours=1)
S = timedelta(seconds=1)


@pytest.mark.parametrize(
    ("finished_at", "canceled", "now", "expected"),
    [
        (None, False, T + 79 * H, ClockStatus.ON_TRACK),
        (None, False, T + 80 * H, ClockStatus.AT_RISK),
        (None, False, DUE, ClockStatus.AT_RISK),
        (None, False, DUE + S, ClockStatus.BREACHED),
        (DUE, False, DUE + 500 * H, ClockStatus.MET),
        (DUE + S, False, T, ClockStatus.MISSED),
        (None, True, T + H, ClockStatus.CANCELED),
        (DUE, True, T + H, ClockStatus.MET),
    ],
    ids=[
        "on_track",
        "at_risk_80pct",
        "at_risk_at_due",
        "breached",
        "met",
        "missed",
        "canceled_open",
        "canceled_but_finished",
    ],
)
def test_clock_status(finished_at, canceled, now, expected):
    got = clock_status(
        started_at=T, due_at=DUE, finished_at=finished_at, canceled=canceled, now=now
    )
    assert got == expected
