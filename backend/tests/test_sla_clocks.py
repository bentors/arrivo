from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from accounts.models import Organization
from orders.models import Order, OrderEvent
from sla.models import ClockStatus, SlaPolicy, SlaStage, StageClock, StoreDayOff
from sla.services import recompute_clocks
from stores.models import Store
from tenancy.context import tenant_context
from tests.factories import make_org, make_store

pytestmark = pytest.mark.django_db

SP = ZoneInfo("America/Sao_Paulo")


def sp(day: int, hour: int = 10, minute: int = 0, second: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, second, tzinfo=SP)


@pytest.fixture
def org() -> Organization:
    return make_org("A")


@pytest.fixture
def store(org: Organization) -> Store:
    return make_store(org)


def make_order(org: Organization, store: Store, external_id: str = "SS-1") -> Order:
    with tenant_context(org.id):
        order: Order = Order.objects.create(
            organization=org,
            store=store,
            external_id=external_id,
            current_stage="placed",
            placed_at=sp(1),
        )
    return order


def add_events(order: Order, events: list[tuple[str, datetime]]) -> None:
    with tenant_context(order.organization_id):
        for type_, at in events:
            OrderEvent.objects.create(
                organization_id=order.organization_id, order=order, type=type_, occurred_at=at
            )


def clocks(order: Order) -> dict[str, StageClock]:
    with tenant_context(order.organization_id):
        return {c.stage: c for c in StageClock.objects.filter(order=order)}


def recompute(order: Order, now: datetime) -> None:
    with tenant_context(order.organization_id):
        recompute_clocks(order, now=now)


def test_paid_then_shipped(org: Organization, store: Store) -> None:
    order = make_order(org, store)
    add_events(order, [("order.paid", sp(7)), ("order.shipped", sp(8))])
    recompute(order, sp(8, 11))
    c = clocks(order)
    h, t = c["handling"], c["transit"]
    assert (h.status, h.target_business_days) == (ClockStatus.MET, 2)
    assert h.due_at == sp(9, 23, 59, 59)
    assert h.finished_at == sp(8)
    assert (t.status, t.target_business_days) == (ClockStatus.ON_TRACK, 7)
    assert t.finished_at is None


def test_duplicate_shipped_earliest_counts(org: Organization, store: Store) -> None:
    order = make_order(org, store)
    add_events(order, [("order.paid", sp(7)), ("order.shipped", sp(9)), ("order.shipped", sp(8))])
    recompute(order, sp(9, 12))
    c = clocks(order)
    assert c["handling"].finished_at == sp(8)
    assert c["transit"].started_at == sp(8)


def test_no_paid_event_no_handling_clock(org: Organization, store: Store) -> None:
    order = make_order(org, store)
    add_events(order, [("order.created", sp(7)), ("order.shipped", sp(8))])
    recompute(order, sp(8, 11))
    assert set(clocks(order)) == {"transit"}

    other = make_order(org, store, "SS-2")
    add_events(other, [("order.created", sp(7)), ("order.canceled", sp(8))])
    recompute(other, sp(8, 11))
    assert clocks(other) == {}


def test_late_paid_creates_closed_clock(org: Organization, store: Store) -> None:
    order = make_order(org, store)
    add_events(order, [("order.shipped", sp(8))])
    recompute(order, sp(8, 11))
    assert set(clocks(order)) == {"transit"}
    add_events(order, [("order.paid", sp(7))])
    recompute(order, sp(8, 12))
    h = clocks(order)["handling"]
    assert h.finished_at == sp(8)
    assert h.status == ClockStatus.MET


def test_canceled_while_open(org: Organization, store: Store) -> None:
    order = make_order(org, store)
    add_events(order, [("order.paid", sp(7)), ("order.canceled", sp(8))])
    recompute(order, sp(8, 11))
    c = clocks(order)
    assert set(c) == {"handling"}
    assert c["handling"].status == ClockStatus.CANCELED

    other = make_order(org, store, "SS-2")
    add_events(other, [("order.paid", sp(7)), ("order.shipped", sp(8)), ("order.canceled", sp(9))])
    recompute(other, sp(9, 11))
    c = clocks(other)
    assert c["handling"].status == ClockStatus.MET
    assert c["transit"].status == ClockStatus.CANCELED


def test_breach_corrected_by_late_finish(org: Organization, store: Store) -> None:
    order = make_order(org, store)
    add_events(order, [("order.paid", sp(7))])
    recompute(order, sp(10))
    assert clocks(order)["handling"].status == ClockStatus.BREACHED
    add_events(order, [("order.shipped", sp(9, 12))])
    recompute(order, sp(10))
    assert clocks(order)["handling"].status == ClockStatus.MET


def test_late_start_recomputes_due_with_stored_target(org: Organization, store: Store) -> None:
    order = make_order(org, store)
    add_events(order, [("order.paid", sp(9))])
    recompute(order, sp(9, 11))
    assert clocks(order)["handling"].target_business_days == 2
    with tenant_context(org.id):
        SlaPolicy.objects.create(
            organization=org, store=store, stage=SlaStage.HANDLING, target_business_days=5
        )
    add_events(order, [("order.paid", sp(7))])
    recompute(order, sp(9, 11))
    h = clocks(order)["handling"]
    assert h.started_at == sp(7)
    assert h.target_business_days == 2
    assert h.due_at == sp(9, 23, 59, 59)


def test_policy_applies_to_new_clocks(org: Organization, store: Store) -> None:
    with tenant_context(org.id):
        SlaPolicy.objects.create(
            organization=org, store=store, stage=SlaStage.HANDLING, target_business_days=4
        )
    order = make_order(org, store)
    add_events(order, [("order.paid", sp(7))])
    recompute(order, sp(7, 11))
    assert clocks(order)["handling"].target_business_days == 4


def test_finish_before_start_is_clamped(org: Organization, store: Store) -> None:
    order = make_order(org, store)
    add_events(order, [("order.paid", sp(8)), ("order.shipped", sp(7))])
    recompute(order, sp(8, 11))
    h = clocks(order)["handling"]
    assert h.finished_at == h.started_at
    assert h.status == ClockStatus.MET


def test_clock_uses_store_timezone(org: Organization) -> None:
    with tenant_context(org.id):
        store = Store.objects.create(organization=org, name="Manaus", timezone="America/Manaus")
        SlaPolicy.objects.create(
            organization=org, store=store, stage=SlaStage.HANDLING, target_business_days=1
        )
    order = make_order(org, store)
    add_events(order, [("order.paid", datetime(2026, 12, 8, 3, 30, tzinfo=UTC))])
    recompute(order, datetime(2026, 12, 8, 4, tzinfo=UTC))
    # 03:30Z is Dec 7 23:30 in Manaus; the next business day is Tue Dec 8.
    assert clocks(order)["handling"].due_at == datetime(
        2026, 12, 8, 23, 59, 59, tzinfo=ZoneInfo("America/Manaus")
    )


def test_recompute_is_idempotent(org: Organization, store: Store) -> None:
    order = make_order(org, store)
    add_events(order, [("order.paid", sp(7)), ("order.shipped", sp(8))])
    recompute(order, sp(8, 11))
    first = {s: (c.pk, c.due_at, c.status) for s, c in clocks(order).items()}
    recompute(order, sp(8, 11))
    second = {s: (c.pk, c.due_at, c.status) for s, c in clocks(order).items()}
    assert first == second
    assert len(second) == 2


def test_finished_clock_due_at_is_frozen(org: Organization, store: Store) -> None:
    order = make_order(org, store)
    add_events(order, [("order.paid", sp(7)), ("order.shipped", sp(8))])
    recompute(order, sp(8, 11))
    assert clocks(order)["handling"].due_at == sp(9, 23, 59, 59)
    with tenant_context(org.id):
        StoreDayOff.objects.create(organization=org, store=store, day=sp(8).date())
    recompute(order, sp(8, 11))
    h = clocks(order)["handling"]
    assert h.due_at == sp(9, 23, 59, 59)
    assert h.status == ClockStatus.MET
    # An earlier start moves started_at, so due_at is recomputed with the day off:
    # Mon 7 = 1, Tue 8 is off, Wed 9 = 2 (without the day off it would be Tue 8).
    add_events(order, [("order.paid", sp(4))])
    recompute(order, sp(8, 11))
    h = clocks(order)["handling"]
    assert h.started_at == sp(4)
    assert h.due_at == sp(9, 23, 59, 59)
    assert h.status == ClockStatus.MET


def test_open_clock_counts_store_days_off(org: Organization, store: Store) -> None:
    with tenant_context(org.id):
        StoreDayOff.objects.create(organization=org, store=store, day=sp(8).date())
    order = make_order(org, store)
    add_events(order, [("order.paid", sp(7))])
    recompute(order, sp(7, 11))
    assert clocks(order)["handling"].due_at == sp(10, 23, 59, 59)
