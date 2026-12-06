from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from rest_framework.test import APIClient

from accounts.models import Membership, Role
from ingestion.models import InboundEvent, Source, Status
from orders.metrics import store_overview
from orders.models import Order
from sla.models import StageClock
from stores.models import Store
from tenancy.context import tenant_context
from tests.factories import make_org, make_store, make_user

pytestmark = pytest.mark.django_db

NOW = datetime(2026, 12, 9, 15, tzinfo=UTC)


def utc(m: int, d: int, h: int) -> datetime:
    return datetime(2026, m, d, h, tzinfo=UTC)


def clock(order: Order, stage: str, status: str, start: datetime, end: datetime | None) -> None:
    StageClock.objects.create(
        organization_id=order.organization_id,
        order=order,
        stage=stage,
        target_business_days=2,
        started_at=start,
        due_at=start + timedelta(days=2),
        finished_at=end,
        status=status,
    )


def order(store: Store, ext: str) -> Order:
    o: Order = Order.objects.create(
        organization_id=store.organization_id, store=store, external_id=ext, placed_at=NOW
    )
    return o


def event(store: Store, n: int, status: str, ago: timedelta) -> None:
    e = InboundEvent.objects.create(
        organization_id=store.organization_id,
        store=store,
        source=Source.API,
        external_event_id=f"e{n}",
        status=status,
    )
    InboundEvent.objects.filter(pk=e.pk).update(received_at=NOW - ago)


def test_overview_matches_hand_computed():
    org = make_org("A", make_user("o@x.com"))
    store = make_store(org)
    other = make_store(org, "Outra")
    with tenant_context(org.id):
        Store.objects.filter(pk=store.pk).update(timezone="America/Sao_Paulo")
        store.refresh_from_db()
        o = {k: order(store, k) for k in "ABCDEFGHI"}
        clock(o["A"], "handling", "met", utc(12, 7, 12), utc(12, 8, 12))
        clock(o["B"], "handling", "met", utc(11, 28, 12), utc(11, 30, 12))
        clock(o["C"], "transit", "missed", utc(12, 4, 1), utc(12, 7, 1))
        clock(o["D"], "handling", "canceled", utc(12, 1, 12), utc(12, 2, 12))
        clock(o["E"], "handling", "met", utc(9, 15, 12), utc(9, 20, 12))
        clock(o["F"], "handling", "breached", utc(11, 1, 12), None)
        clock(o["G"], "handling", "at_risk", utc(12, 7, 12), None)
        clock(o["H"], "handling", "met", utc(12, 1, 12), utc(12, 2, 12))
        clock(o["H"], "transit", "breached", utc(12, 2, 12), None)
        clock(o["I"], "handling", "canceled", utc(12, 1, 12), None)
        clock(order(other, "Z"), "handling", "breached", utc(11, 1, 12), None)
        event(store, 1, Status.REJECTED, timedelta(days=1))
        event(store, 2, Status.REJECTED, timedelta(days=6))
        event(store, 3, Status.REJECTED, timedelta(days=8))
        event(store, 4, Status.PROCESSED, timedelta(days=1))
        got = store_overview(store, NOW)
    assert (got["late"], got["at_risk"]) == (2, 1)
    weekly = got["weekly"]
    assert len(weekly) == 12
    assert weekly[0]["week_start"] == date(2026, 9, 21)
    assert weekly[-1] == {"week_start": date(2026, 12, 7), "met": 1, "missed": 0}
    assert weekly[-2] == {"week_start": date(2026, 11, 30), "met": 2, "missed": 1}
    assert all(w["met"] == w["missed"] == 0 for w in weekly[:-2])
    assert got["stage_avg_seconds"] == {"handling": 115200.0, "transit": 259200.0}
    assert got["rejected_last_7d"] == 2


def test_overview_empty_store():
    org = make_org("A", make_user("o@x.com"))
    store = make_store(org)
    with tenant_context(org.id):
        got = store_overview(store, NOW)
    assert (got["late"], got["at_risk"], got["rejected_last_7d"]) == (0, 0, 0)
    assert len(got["weekly"]) == 12
    assert all(w["met"] == w["missed"] == 0 for w in got["weekly"])
    assert got["stage_avg_seconds"] == {"handling": None, "transit": None}


def test_overview_api():
    owner, viewer, other = make_user("o@x.com"), make_user("v@x.com"), make_user("b@x.com")
    org = make_org("A", owner)
    org_b = make_org("B", other)
    Membership.objects.create(user=viewer, organization=org, role=Role.VIEWER)
    store = make_store(org)
    store_b = make_store(org_b, "B")
    c = APIClient()
    c.force_login(viewer)
    r = c.get(f"/api/orgs/{org.id}/stores/{store.id}/overview/")
    assert r.status_code == 200
    body: dict[str, Any] = r.json()
    assert set(body) == {"late", "at_risk", "weekly", "stage_avg_seconds", "rejected_last_7d"}
    assert c.get(f"/api/orgs/{org.id}/stores/{store_b.id}/overview/").status_code == 404
    assert c.get(f"/api/orgs/{org_b.id}/stores/{store_b.id}/overview/").status_code == 404
