from datetime import UTC, datetime, timedelta
from itertools import count
from typing import Any

import pytest
from django.conf import settings

from orders.models import Order
from sla.calendar import clock_status
from sla.models import ClockStatus, SlaStage, StageClock
from sla.tasks import refresh_open_clocks
from stores.models import Store
from tenancy.context import current_org_id, tenant_context
from tests.factories import make_org, make_store

pytestmark = pytest.mark.django_db

START = datetime(2026, 12, 1, 10, tzinfo=UTC)
DUE = START + timedelta(days=10)  # at_risk from START + 8 days
_ids = count()


def make_clock(store: Store, status: str, *, finished: bool = False) -> int:
    with tenant_context(store.organization_id):
        order = Order.objects.create(
            organization_id=store.organization_id,
            store=store,
            external_id=f"O-{next(_ids)}",
            current_stage="paid",
            placed_at=START,
        )
        clock = StageClock.objects.create(
            organization_id=store.organization_id,
            order=order,
            stage=SlaStage.HANDLING,
            target_business_days=2,
            started_at=START,
            due_at=DUE,
            finished_at=START + timedelta(days=1) if finished else None,
            status=status,
        )
    return int(clock.id)


def status_of(store: Store, clock_id: int) -> str:
    with tenant_context(store.organization_id):
        return str(StageClock.objects.get(id=clock_id).status)


def test_refresh_moves_open_clocks(monkeypatch: pytest.MonkeyPatch) -> None:
    store_a, store_b = make_store(make_org("A")), make_store(make_org("B"))
    now = START + timedelta(days=9)
    monkeypatch.setattr("sla.tasks.timezone.now", lambda: now)
    risk = make_clock(store_a, ClockStatus.ON_TRACK)
    late = make_clock(store_a, ClockStatus.AT_RISK)
    # past due but still reads at_risk: moves to breached
    with tenant_context(store_a.organization_id):
        StageClock.objects.filter(id=late).update(due_at=START + timedelta(days=5))
    fine = make_clock(store_a, ClockStatus.ON_TRACK)
    with tenant_context(store_a.organization_id):
        StageClock.objects.filter(id=fine).update(started_at=now - timedelta(days=1))
    met = make_clock(store_a, ClockStatus.MET, finished=True)
    canceled = make_clock(store_a, ClockStatus.CANCELED)
    other = make_clock(store_b, ClockStatus.ON_TRACK)
    with tenant_context(store_b.organization_id):
        StageClock.objects.filter(id=other).update(due_at=START + timedelta(days=3))

    assert refresh_open_clocks() == 3
    assert status_of(store_a, risk) == ClockStatus.AT_RISK
    assert status_of(store_a, late) == ClockStatus.BREACHED
    assert status_of(store_a, fine) == ClockStatus.ON_TRACK
    assert status_of(store_a, met) == ClockStatus.MET
    assert status_of(store_a, canceled) == ClockStatus.CANCELED
    assert status_of(store_b, other) == ClockStatus.BREACHED


def test_refresh_skips_clock_changed_since_read(monkeypatch: pytest.MonkeyPatch) -> None:
    store = make_store(make_org("A"))
    monkeypatch.setattr("sla.tasks.timezone.now", lambda: START + timedelta(days=9))
    clock_id = make_clock(store, ClockStatus.ON_TRACK)
    real = clock_status

    def racing(**kwargs: Any) -> ClockStatus:
        # the row is finished by someone else between our read and our write
        StageClock.objects.filter(id=clock_id).update(
            status=ClockStatus.MET, finished_at=START + timedelta(days=2)
        )
        return real(**kwargs)

    monkeypatch.setattr("sla.services.clock_status", racing)

    assert refresh_open_clocks() == 0
    assert status_of(store, clock_id) == ClockStatus.MET


def test_beat_schedule_registered() -> None:
    tasks = {e["task"] for e in settings.CELERY_BEAT_SCHEDULE.values()}
    assert "sla.tasks.refresh_open_clocks" in tasks


def test_generation_failure_keeps_refresh_and_later_orgs(monkeypatch: pytest.MonkeyPatch) -> None:
    from alerts.models import AlertSetting, Notification
    from alerts.services import generate_notifications

    stores = [make_store(make_org("A")), make_store(make_org("B"))]
    monkeypatch.setattr("sla.tasks.timezone.now", lambda: START + timedelta(days=9))
    clocks = []
    for s in stores:
        clocks.append(make_clock(s, ClockStatus.ON_TRACK))
        with tenant_context(s.organization_id):
            AlertSetting.objects.create(
                organization_id=s.organization_id, store=s, recipients=["a@x.com"]
            )
    calls = []

    def flaky(now: Any) -> int:
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("boom")
        return generate_notifications(now)

    monkeypatch.setattr("sla.tasks.generate_notifications", flaky)

    assert refresh_open_clocks() == 2
    statuses = [status_of(s, c) for s, c in zip(stores, clocks, strict=True)]
    assert statuses == [ClockStatus.AT_RISK] * 2
    made = 0
    for s in stores:
        with tenant_context(s.organization_id):
            made += Notification.objects.count()
    assert made == 1


def test_update_failure_in_one_org_does_not_stop_others(monkeypatch: pytest.MonkeyPatch) -> None:
    from sla.services import update_open_statuses

    bad, good = make_store(make_org("A")), make_store(make_org("B"))
    monkeypatch.setattr("sla.tasks.timezone.now", lambda: START + timedelta(days=9))
    bad_clock = make_clock(bad, ClockStatus.ON_TRACK)
    good_clock = make_clock(good, ClockStatus.ON_TRACK)

    def flaky(now: Any) -> int:
        if current_org_id() == bad.organization_id:
            raise RuntimeError("boom")
        return update_open_statuses(now)

    monkeypatch.setattr("sla.tasks.update_open_statuses", flaky)
    assert refresh_open_clocks() == 1
    assert status_of(bad, bad_clock) == ClockStatus.ON_TRACK
    assert status_of(good, good_clock) == ClockStatus.AT_RISK
