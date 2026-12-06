from datetime import timedelta
from typing import Any

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import Membership, Role, User
from ingestion.models import InboundEvent, Source, Status
from stores.models import Store
from tenancy.context import tenant_context
from tests.factories import make_org, make_store, make_user

pytestmark = pytest.mark.django_db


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
    return f"/api/orgs/{org_id}/stores/{store.id}/rejected-events/"


def make_event(store: Store, ext: str, status: str, age: timedelta = timedelta()) -> InboundEvent:
    with tenant_context(store.organization_id):
        event: InboundEvent = InboundEvent.objects.create(
            organization_id=store.organization_id,
            store=store,
            source=Source.API,
            external_event_id=ext,
            status=status,
            error="type: invalid_choice" if status == Status.REJECTED else None,
        )
        InboundEvent.objects.filter(pk=event.pk).update(received_at=timezone.now() - age)
    return event


def test_lists_only_rejected_newest_first(world):
    store = world["store"]
    old = make_event(store, "old", Status.REJECTED, timedelta(hours=2))
    new = make_event(store, "new", Status.REJECTED, timedelta(hours=1))
    make_event(store, "pend", Status.PENDING)
    r = client_for(world["owner"]).get(url(world["org"].id, store))
    assert r.status_code == 200
    assert r.json()["count"] == 2
    items = r.json()["results"]
    assert [i["id"] for i in items] == [new.id, old.id]
    assert set(items[0]) == {"id", "external_event_id", "event_type", "error", "received_at"}
    assert items[0]["error"] == "type: invalid_choice"


def test_paginates_25_per_page(world):
    store = world["store"]
    for i in range(30):
        make_event(store, f"e{i}", Status.REJECTED, timedelta(minutes=i))
    c = client_for(world["owner"])
    page1 = c.get(url(world["org"].id, store)).json()
    assert len(page1["results"]) == 25
    assert page1["count"] == 30
    assert page1["next"]
    page2 = c.get(url(world["org"].id, store) + "?page=2").json()
    assert len(page2["results"]) == 5


def test_page_out_of_range_404(world):
    r = client_for(world["owner"]).get(url(world["org"].id, world["store"]) + "?page=999")
    assert r.status_code == 404


def test_viewer_can_read(world):
    r = client_for(world["viewer"]).get(url(world["org"].id, world["store"]))
    assert r.status_code == 200


def test_other_org_store_404(world):
    store_b = make_store(world["org_b"], "B")
    c = client_for(world["owner"])
    assert c.get(url(world["org"].id, store_b)).status_code == 404
    assert c.get(url(world["org_b"].id, store_b)).status_code == 404
