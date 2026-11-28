from typing import Any

import pytest
from django.db import connection
from rest_framework.test import APIClient

from accounts.models import Membership, Role, User
from stores.models import Store
from stores.views import StoreViewSet
from tenancy.context import current_org_id, tenant_context
from tests.factories import make_org, make_store, make_user

pytestmark = pytest.mark.django_db


@pytest.fixture
def world() -> dict[str, Any]:
    owner_a = make_user("oa@x.com")
    member_a = make_user("ma@x.com")
    viewer_a = make_user("va@x.com")
    owner_b = make_user("ob@x.com")
    org_a = make_org("A", owner_a)
    org_b = make_org("B", owner_b)
    Membership.objects.create(user=member_a, organization=org_a, role=Role.MEMBER)
    Membership.objects.create(user=viewer_a, organization=org_a, role=Role.VIEWER)
    return {
        "owner_a": owner_a,
        "member_a": member_a,
        "viewer_a": viewer_a,
        "owner_b": owner_b,
        "org_a": org_a,
        "org_b": org_b,
    }


def client_for(user: User) -> APIClient:
    c = APIClient()
    c.force_login(user)
    return c


def test_member_creates_and_lists_stores(world):
    c = client_for(world["member_a"])
    url = f"/api/orgs/{world['org_a'].id}/stores/"
    r = c.post(url, {"name": "Loja 1", "timezone": "America/Recife"}, format="json")
    assert r.status_code == 201
    assert set(r.json()) == {"id", "name", "timezone", "created_at"}
    r = c.get(url)
    assert r.status_code == 200
    assert [s["name"] for s in r.json()] == ["Loja 1"]
    sid = r.json()[0]["id"]
    r = c.patch(f"{url}{sid}/", {"name": "Loja 2"}, format="json")
    assert r.status_code == 200
    assert r.json()["name"] == "Loja 2"


def test_viewer_can_read_stores(world):
    make_store(world["org_a"], "Loja")
    r = client_for(world["viewer_a"]).get(f"/api/orgs/{world['org_a'].id}/stores/")
    assert r.status_code == 200
    assert len(r.json()) == 1


@pytest.mark.parametrize("method", ["post", "patch"])
def test_viewer_cannot_write_stores(world, method):
    store = make_store(world["org_a"], "Loja")
    base = f"/api/orgs/{world['org_a'].id}/stores/"
    c = client_for(world["viewer_a"])
    if method == "post":
        r = c.post(base, {"name": "X"}, format="json")
    else:
        r = c.patch(f"{base}{store.id}/", {"name": "X"}, format="json")
    assert r.status_code == 403


def test_non_member_gets_404(world):
    r = client_for(world["owner_b"]).get(f"/api/orgs/{world['org_a'].id}/stores/")
    assert r.status_code == 404


def test_other_org_store_is_404_inside_own_org(world):
    store_b = make_store(world["org_b"], "B")
    r = client_for(world["owner_a"]).get(f"/api/orgs/{world['org_a'].id}/stores/{store_b.id}/")
    assert r.status_code == 404


def test_invalid_timezone_rejected(world):
    r = client_for(world["owner_a"]).post(
        f"/api/orgs/{world['org_a'].id}/stores/",
        {"name": "X", "timezone": "Mars/Base"},
        format="json",
    )
    assert r.status_code == 400


def test_anonymous_gets_403(world):
    assert APIClient().get(f"/api/orgs/{world['org_a'].id}/stores/").status_code == 403


def test_context_cleared_after_request(world):
    make_store(world["org_a"], "Loja")
    r = client_for(world["owner_a"]).get(f"/api/orgs/{world['org_a'].id}/stores/")
    assert r.status_code == 200
    assert current_org_id() is None
    with connection.cursor() as cur:
        cur.execute("select count(*) from stores_store")
        assert cur.fetchone()[0] == 0


def test_context_cleared_after_404(world):
    client_for(world["owner_b"]).get(f"/api/orgs/{world['org_a'].id}/stores/")
    assert current_org_id() is None


def test_context_cleared_after_handler_exception(world, monkeypatch):
    def boom(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(StoreViewSet, "list", boom)
    c = client_for(world["owner_a"])
    with pytest.raises(RuntimeError):
        c.get(f"/api/orgs/{world['org_a'].id}/stores/")
    assert current_org_id() is None


def test_client_cannot_set_organization(world):
    r = client_for(world["owner_a"]).post(
        f"/api/orgs/{world['org_a'].id}/stores/",
        {"name": "X", "organization": str(world["org_b"].id)},
        format="json",
    )
    assert r.status_code == 201
    with tenant_context(world["org_a"].id):
        assert Store.objects.filter(name="X").count() == 1
    with tenant_context(world["org_b"].id):
        assert Store.objects.filter(name="X").count() == 0


def test_non_member_write_gets_404(world):
    r = client_for(world["owner_b"]).post(
        f"/api/orgs/{world['org_a'].id}/stores/", {"name": "X"}, format="json"
    )
    assert r.status_code == 404
