from typing import Any

import pytest
from rest_framework.test import APIClient

from accounts.models import Membership, Role, User
from sla.models import ClockStatus, SlaPolicy, SlaStage, StageClock, StoreDayOff
from tenancy.context import tenant_context
from tests.factories import make_org, make_store, make_user
from tests.test_sla_clocks import add_events, make_order, recompute, sp

pytestmark = pytest.mark.django_db


@pytest.fixture
def world() -> dict[str, Any]:
    owner = make_user("oa@x.com")
    viewer = make_user("va@x.com")
    org = make_org("A", owner)
    org_b = make_org("B", make_user("ob@x.com"))
    Membership.objects.create(user=viewer, organization=org, role=Role.VIEWER)
    return {
        "owner": owner,
        "viewer": viewer,
        "org": org,
        "org_b": org_b,
        "store": make_store(org, "Loja"),
    }


def client_for(user: User) -> APIClient:
    c = APIClient()
    c.force_login(user)
    return c


def url(w: dict[str, Any]) -> str:
    return f"/api/orgs/{w['org'].id}/stores/{w['store'].id}/sla-policy/"


def policy_count(w: dict[str, Any]) -> int:
    with tenant_context(w["org"].id):
        return SlaPolicy.objects.count()


def test_get_returns_defaults(world):
    r = client_for(world["owner"]).get(url(world))
    assert r.status_code == 200
    assert r.json() == {"handling": 2, "transit": 7}


def test_put_saves_and_get_reads_back(world):
    c = client_for(world["owner"])
    body = {"handling": 3, "transit": 10}
    r = c.put(url(world), body, format="json")
    assert r.status_code == 200
    assert r.json() == body
    assert c.get(url(world)).json() == body
    assert c.put(url(world), {"handling": 4, "transit": 10}, format="json").json()["handling"] == 4
    assert policy_count(world) == 2


@pytest.mark.parametrize(
    "body",
    [
        {"handling": 0, "transit": 7},
        {"handling": 2, "transit": 61},
        {"handling": "x", "transit": 7},
        {"handling": 2},
    ],
)
def test_put_rejects_out_of_range(world, body):
    r = client_for(world["owner"]).put(url(world), body, format="json")
    assert r.status_code == 400
    assert policy_count(world) == 0


def test_viewer_cannot_put(world):
    c = client_for(world["viewer"])
    assert c.put(url(world), {"handling": 3, "transit": 4}, format="json").status_code == 403
    assert c.get(url(world)).status_code == 200


def test_other_org_store_404(world):
    store_b = make_store(world["org_b"], "B")
    c = client_for(world["owner"])
    u = f"/api/orgs/{world['org'].id}/stores/{store_b.id}/sla-policy/"
    assert c.get(u).status_code == 404
    assert c.put(u, {"handling": 3, "transit": 4}, format="json").status_code == 404


def off_url(w: dict[str, Any], pk: int | None = None) -> str:
    base = f"/api/orgs/{w['org'].id}/stores/{w['store'].id}/days-off/"
    return base if pk is None else f"{base}{pk}/"


def test_days_off_crud(world):
    c = client_for(world["owner"])
    r = c.post(off_url(world), {"day": "2026-12-24", "reason": "Véspera"}, format="json")
    assert r.status_code == 201
    pk = r.json()["id"]
    assert len(c.get(off_url(world)).json()) == 1
    assert c.delete(off_url(world, pk)).status_code == 204
    assert c.get(off_url(world)).json() == []


def test_duplicate_day_off_400(world):
    c = client_for(world["owner"])
    assert c.post(off_url(world), {"day": "2026-12-24"}, format="json").status_code == 201
    r = c.post(off_url(world), {"day": "2026-12-24"}, format="json")
    assert r.status_code == 400
    assert r.json() == {"day": ["duplicate"]}
    assert len(c.get(off_url(world)).json()) == 1


def test_viewer_cannot_write_days_off(world):
    owner = client_for(world["owner"])
    pk = owner.post(off_url(world), {"day": "2026-12-24"}, format="json").json()["id"]
    c = client_for(world["viewer"])
    assert c.post(off_url(world), {"day": "2026-12-25"}, format="json").status_code == 403
    assert c.delete(off_url(world, pk)).status_code == 403
    assert c.get(off_url(world)).status_code == 200


def test_other_org_days_off_404(world):
    store_b = make_store(world["org_b"], "B")
    with tenant_context(world["org_b"].id):
        day_b = StoreDayOff.objects.create(
            organization=world["org_b"], store=store_b, day="2026-12-24"
        )
    c = client_for(world["owner"])
    u = f"/api/orgs/{world['org'].id}/stores/{store_b.id}/days-off/"
    assert c.get(u).status_code == 404
    assert c.post(u, {"day": "2026-12-25"}, format="json").status_code == 404
    assert c.delete(off_url(world, day_b.id)).status_code == 404


def test_day_off_moves_open_deadlines_only(world):
    org, store = world["org"], world["store"]
    open_order = make_order(org, store, "O-1")
    done_order = make_order(org, store, "O-2")
    add_events(open_order, [("order.paid", sp(7))])
    add_events(done_order, [("order.paid", sp(7)), ("order.shipped", sp(8))])
    for o in (open_order, done_order):
        recompute(o, sp(7))

    def handling(o: Any) -> StageClock:
        with tenant_context(org.id):
            clock: StageClock = StageClock.objects.get(order=o, stage=SlaStage.HANDLING)
            return clock

    assert handling(open_order).due_at.astimezone(sp(1).tzinfo).day == 9
    c = client_for(world["owner"])
    pk = c.post(off_url(world), {"day": "2026-12-08"}, format="json").json()["id"]
    assert handling(open_order).due_at.astimezone(sp(1).tzinfo).day == 10
    done = handling(done_order)
    assert done.due_at.astimezone(sp(1).tzinfo).day == 9
    assert done.status == ClockStatus.MET
    c.delete(off_url(world, pk))
    assert handling(open_order).due_at.astimezone(sp(1).tzinfo).day == 9


def test_timezone_change_recomputes_open_deadlines(world):
    org, store = world["org"], world["store"]
    with tenant_context(org.id):
        SlaPolicy.objects.create(
            organization=org, store=store, stage=SlaStage.HANDLING, target_business_days=1
        )
    order = make_order(org, store, "O-TZ")
    add_events(order, [("order.paid", sp(7, 22, 30))])
    recompute(order, sp(7, 23))
    r = client_for(world["owner"]).patch(
        f"/api/orgs/{org.id}/stores/{store.id}/", {"timezone": "America/Manaus"}, format="json"
    )
    assert r.status_code == 200
    with tenant_context(org.id):
        clock = StageClock.objects.get(order=order, stage=SlaStage.HANDLING)
    assert clock.due_at.isoformat() == "2026-12-09T03:59:59+00:00"
