from datetime import UTC, datetime, timedelta
from itertools import count

import pytest

from alerts.models import AlertSetting, Notification
from alerts.services import generate_notifications
from orders.models import Order
from sla.models import ClockStatus, SlaStage, StageClock
from sla.tasks import refresh_open_clocks
from stores.models import Store
from tenancy.context import tenant_context
from tests.factories import make_org, make_store

pytestmark = pytest.mark.django_db

START = datetime(2026, 12, 1, 10, tzinfo=UTC)
DUE = START + timedelta(days=10)
_ids = count()


def make_clock(
    store: Store, status: str, *, stage: str = SlaStage.HANDLING, finished: bool = False
) -> Order:
    with tenant_context(store.organization_id):
        order: Order = Order.objects.create(
            organization_id=store.organization_id,
            store=store,
            external_id=f"O-{next(_ids)}",
            current_stage="paid",
            placed_at=START,
        )
        StageClock.objects.create(
            organization_id=store.organization_id,
            order=order,
            stage=stage,
            target_business_days=2,
            started_at=START,
            due_at=DUE,
            finished_at=START + timedelta(days=1) if finished else None,
            status=status,
        )
    return order


def setting(
    store: Store,
    recipients: list[str] | None = None,
    *,
    at_risk: bool = True,
    breached: bool = True,
) -> None:
    with tenant_context(store.organization_id):
        AlertSetting.objects.create(
            organization_id=store.organization_id,
            store=store,
            recipients=["a@x.com"] if recipients is None else recipients,
            notify_at_risk=at_risk,
            notify_breached=breached,
        )


def generate(store: Store) -> int:
    with tenant_context(store.organization_id):
        return generate_notifications(START)


def rows(store: Store) -> list[tuple[int, str, str]]:
    with tenant_context(store.organization_id):
        return sorted(Notification.objects.values_list("order_id", "stage", "level"))


def test_open_at_risk_and_breached_create_one_each() -> None:
    store = make_store(make_org())
    setting(store)
    risk = make_clock(store, ClockStatus.AT_RISK)
    late = make_clock(store, ClockStatus.BREACHED)
    assert generate(store) == 2
    assert rows(store) == sorted(
        [(risk.id, "handling", "at_risk"), (late.id, "handling", "breached")]
    )


def test_repeated_runs_do_not_duplicate() -> None:
    store = make_store(make_org())
    setting(store)
    make_clock(store, ClockStatus.BREACHED)
    assert generate(store) == 1
    assert generate(store) == 0
    assert len(rows(store)) == 1


def test_at_risk_then_breached_adds_second_level() -> None:
    store = make_store(make_org())
    setting(store)
    order = make_clock(store, ClockStatus.AT_RISK)
    generate(store)
    with tenant_context(store.organization_id):
        StageClock.objects.filter(order=order).update(status=ClockStatus.BREACHED)
    assert generate(store) == 1
    assert rows(store) == [(order.id, "handling", "at_risk"), (order.id, "handling", "breached")]


def test_ignores_on_track_finished_and_canceled() -> None:
    store = make_store(make_org())
    setting(store)
    make_clock(store, ClockStatus.ON_TRACK)
    make_clock(store, ClockStatus.MET, finished=True)
    make_clock(store, ClockStatus.CANCELED)
    assert generate(store) == 0


def test_disabled_level_skipped() -> None:
    store = make_store(make_org())
    setting(store, at_risk=False)
    make_clock(store, ClockStatus.AT_RISK)
    late = make_clock(store, ClockStatus.BREACHED)
    assert generate(store) == 1
    assert rows(store) == [(late.id, "handling", "breached")]


def test_no_recipients_or_no_setting_skipped() -> None:
    org = make_org()
    empty, bare = make_store(org, "A"), make_store(org, "B")
    setting(empty, recipients=[])
    make_clock(empty, ClockStatus.BREACHED)
    make_clock(bare, ClockStatus.BREACHED)
    assert generate(empty) == 0


def test_only_stores_with_settings() -> None:
    org = make_org()
    one, two = make_store(org, "A"), make_store(org, "B")
    setting(one)
    notified = make_clock(one, ClockStatus.BREACHED)
    make_clock(two, ClockStatus.BREACHED)
    assert generate(one) == 1
    assert rows(one) == [(notified.id, "handling", "breached")]


def test_generation_is_scoped_to_the_current_org() -> None:
    a, b = make_store(make_org("A")), make_store(make_org("B"))
    setting(a)
    setting(b)
    make_clock(a, ClockStatus.BREACHED)
    make_clock(b, ClockStatus.BREACHED)
    assert generate(a) == 1
    assert len(rows(a)) == 1
    assert rows(b) == []


def test_refresh_open_clocks_generates(monkeypatch: pytest.MonkeyPatch) -> None:
    store = make_store(make_org())
    setting(store)
    monkeypatch.setattr("sla.tasks.timezone.now", lambda: START + timedelta(days=11))
    order = make_clock(store, ClockStatus.AT_RISK)
    refresh_open_clocks()
    assert rows(store) == [(order.id, "handling", "breached")]


def test_no_at_risk_when_breached_already_exists() -> None:
    store = make_store(make_org())
    setting(store)
    order = make_clock(store, ClockStatus.BREACHED)
    assert generate(store) == 1
    with tenant_context(store.organization_id):
        Notification.objects.update(emailed_at=START)
        StageClock.objects.filter(order=order).update(status=ClockStatus.AT_RISK)
    assert generate(store) == 0
    assert rows(store) == [(order.id, "handling", "breached")]
