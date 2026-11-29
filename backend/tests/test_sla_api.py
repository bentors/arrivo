from typing import Any

import pytest
from rest_framework.test import APIClient

from accounts.models import Membership, Role, User
from sla.models import SlaPolicy
from tenancy.context import tenant_context
from tests.factories import make_org, make_store, make_user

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
