from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from rest_framework.test import APIClient

from accounts.models import Membership, Role, User
from orders.models import Order, Stage
from sla.models import ClockStatus, SlaStage, StageClock
from stores.models import Store
from tenancy.context import tenant_context
from tests.factories import make_org, make_store, make_user

pytestmark = pytest.mark.django_db

T0 = datetime(2026, 12, 1, 12, tzinfo=ZoneInfo("UTC"))


@pytest.fixture
def world() -> dict[str, Any]:
    owner = make_user("oa@x.com")
    viewer = make_user("va@x.com")
    other = make_user("ob@x.com")
    org = make_org("A", owner)
    org_b = make_org("B", other)
    Membership.objects.create(user=viewer, organization=org, role=Role.VIEWER)
    return {
        "owner": owner,
        "viewer": viewer,
        "other": other,
        "org": org,
        "org_b": org_b,
        "store": make_store(org, "Loja"),
    }


def client_for(user: User) -> APIClient:
    c = APIClient()
    c.force_login(user)
    return c


def url(org_id: Any, store: Store) -> str:
    return f"/api/orgs/{org_id}/stores/{store.id}/orders/"


def make_order(
    store: Store,
    ext: str,
    placed_at: datetime = T0,
    stage: str = Stage.PLACED,
    clocks: tuple[tuple[str, str, bool], ...] = (),
) -> Order:
    """clocks: (sla stage, status, finished); later entries start later."""
    with tenant_context(store.organization_id):
        order: Order = Order.objects.create(
            organization_id=store.organization_id,
            store=store,
            external_id=ext,
            current_stage=stage,
            placed_at=placed_at,
        )
        for i, (sla_stage, status, finished) in enumerate(clocks):
            started = placed_at + timedelta(hours=i)
            StageClock.objects.create(
                organization_id=store.organization_id,
                order=order,
                stage=sla_stage,
                target_business_days=2,
                started_at=started,
                due_at=started + timedelta(days=2),
                finished_at=started + timedelta(hours=1) if finished else None,
                status=status,
            )
    return order


def get(
    world: dict[str, Any], query: str = "", store: Store | None = None, who: str = "owner"
) -> Any:
    return client_for(world[who]).get(url(world["org"].id, store or world["store"]) + query)


def test_lists_newest_first_paginated(world):
    store = world["store"]
    for i in range(3):
        make_order(store, f"o{i}", T0 + timedelta(hours=i))
    r = get(world)
    assert r.status_code == 200
    body = r.json()
    assert body["count"] == 3
    assert [o["external_id"] for o in body["results"]] == ["o2", "o1", "o0"]
    assert set(body["results"][0]) == {
        "id",
        "external_id",
        "placed_at",
        "current_stage",
        "sla_status",
        "tracking_code",
    }


def test_sla_status_rules(world):
    store = world["store"]
    make_order(
        store,
        "risk",
        clocks=((SlaStage.HANDLING, ClockStatus.MET, True), (SlaStage.TRANSIT, "at_risk", False)),
    )
    make_order(
        store,
        "missed",
        clocks=((SlaStage.HANDLING, ClockStatus.MET, True), (SlaStage.TRANSIT, "missed", True)),
    )
    make_order(store, "canc", clocks=((SlaStage.HANDLING, ClockStatus.CANCELED, False),))
    got = {o["external_id"]: o["sla_status"] for o in get(world).json()["results"]}
    assert got == {"risk": "at_risk", "missed": "missed", "canc": "canceled"}


def test_sla_status_tie_prefers_later_stage(world):
    store = world["store"]
    order = make_order(store, "tie")
    with tenant_context(store.organization_id):
        for stage, status in ((SlaStage.HANDLING, ClockStatus.MET), (SlaStage.TRANSIT, "missed")):
            StageClock.objects.create(
                organization_id=store.organization_id,
                order=order,
                stage=stage,
                target_business_days=2,
                started_at=T0,
                due_at=T0 + timedelta(days=2),
                finished_at=T0 + timedelta(hours=1),
                status=status,
            )
    assert get(world).json()["results"][0]["sla_status"] == "missed"


def test_order_without_clock(world):
    store = world["store"]
    make_order(store, "none")
    make_order(store, "ok", clocks=((SlaStage.HANDLING, ClockStatus.ON_TRACK, False),))
    items = get(world).json()["results"]
    assert {o["external_id"]: o["sla_status"] for o in items} == {"none": None, "ok": "on_track"}
    res = get(world, "?sla_status=on_track").json()["results"]
    assert [o["external_id"] for o in res] == ["ok"]


def test_filters(world):
    store = world["store"]
    make_order(store, "ship", stage=Stage.SHIPPED)
    make_order(store, "br", clocks=((SlaStage.HANDLING, ClockStatus.BREACHED, False),))
    assert [o["external_id"] for o in get(world, "?stage=shipped").json()["results"]] == ["ship"]
    assert [o["external_id"] for o in get(world, "?sla_status=breached").json()["results"]] == [
        "br"
    ]


def test_placed_range_uses_store_timezone(world):
    store = world["store"]
    with tenant_context(store.organization_id):
        Store.objects.filter(pk=store.pk).update(timezone="America/Sao_Paulo")
    make_order(store, "in", datetime(2026, 12, 2, 2, 30, tzinfo=ZoneInfo("UTC")))
    make_order(store, "out", datetime(2026, 12, 2, 3, 30, tzinfo=ZoneInfo("UTC")))
    r = get(world, "?placed_from=2026-12-01&placed_to=2026-12-01").json()
    assert [o["external_id"] for o in r["results"]] == ["in"]
    assert get(world, "?placed_from=2026-12-03&placed_to=2026-12-01").json()["count"] == 0


def test_bad_filters_400(world):
    assert get(world, "?sla_status=foo").status_code == 400
    assert get(world, "?placed_from=31/12/2026").status_code == 400
    assert get(world, "?placed_to=9999-12-31").status_code == 400


def test_viewer_can_read(world):
    assert get(world, who="viewer").status_code == 200


def test_other_org_store_404(world):
    store_b = make_store(world["org_b"], "B")
    c = client_for(world["owner"])
    assert c.get(url(world["org"].id, store_b)).status_code == 404
    assert c.get(url(world["org_b"].id, store_b)).status_code == 404


def test_only_this_store(world):
    other_store = make_store(world["org"], "Outra")
    make_order(other_store, "elsewhere")
    make_order(world["store"], "here")
    assert [o["external_id"] for o in get(world).json()["results"]] == ["here"]


def detail(
    world: dict[str, Any],
    order: Order,
    store: Store | None = None,
    who: str = "owner",
    org: Any = None,
) -> Any:
    s = store or world["store"]
    org = org or world["org"]
    return client_for(world[who]).get(f"/api/orgs/{org.id}/stores/{s.id}/orders/{order.id}/")


def test_order_detail_timeline(world):
    order = make_order(world["store"], "d1", clocks=(("handling", ClockStatus.MET, True),))
    with tenant_context(order.organization_id):
        for t, h in (("order.paid", 5), ("order.created", 1)):
            order.events.create(
                organization_id=order.organization_id,
                type=t,
                occurred_at=T0 + timedelta(hours=h),
            )
    r = detail(world, order)
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {
        "id",
        "external_id",
        "placed_at",
        "current_stage",
        "tracking_code",
        "events",
        "clocks",
    }
    assert [e["type"] for e in body["events"]] == ["order.created", "order.paid"]
    assert set(body["events"][0]) == {"type", "occurred_at"}
    assert len(body["clocks"]) == 1
    c = body["clocks"][0]
    assert set(c) == {
        "stage",
        "target_business_days",
        "started_at",
        "due_at",
        "finished_at",
        "status",
    }
    assert (c["stage"], c["target_business_days"], c["status"]) == ("handling", 2, "met")
    assert "payload" not in r.content.decode()
    assert "inbound_event" not in r.content.decode()


def test_order_of_other_store_404(world):
    order_b = make_order(make_store(world["org"], "Outra"), "x")
    assert detail(world, order_b).status_code == 404


def test_order_other_org_404(world):
    store_b = make_store(world["org_b"], "B")
    order_b = make_order(store_b, "x")
    assert detail(world, order_b, store=store_b).status_code == 404
    assert detail(world, order_b, store=store_b, org=world["org_b"]).status_code == 404


def test_viewer_can_read_detail(world):
    assert detail(world, make_order(world["store"], "v"), who="viewer").status_code == 200
