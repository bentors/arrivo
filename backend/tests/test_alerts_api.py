from typing import Any

import pytest
from rest_framework.test import APIClient

from accounts.models import Membership, Role, User
from tests.factories import make_org, make_store, make_user

pytestmark = pytest.mark.django_db

DEFAULTS = {"recipients": [], "notify_at_risk": True, "notify_breached": True}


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
        "store": make_store(org, "Loja"),
        "other_store": make_store(org_b, "Outra"),
    }


def client_for(user: User) -> APIClient:
    c = APIClient()
    c.force_login(user)
    return c


def url(w: dict[str, Any], store_key: str = "store") -> str:
    return f"/api/orgs/{w['org'].id}/stores/{w[store_key].id}/alert-settings/"


def test_get_defaults_without_row(world):
    r = client_for(world["owner"]).get(url(world))
    assert r.status_code == 200
    assert r.json() == DEFAULTS


def test_put_normalizes_recipients(world):
    c = client_for(world["owner"])
    body = {**DEFAULTS, "recipients": [" A@X.com", "a@x.com", "b@y.com"]}
    r = c.put(url(world), body, format="json")
    assert r.status_code == 200
    assert r.json()["recipients"] == ["a@x.com", "b@y.com"]
    assert c.get(url(world)).json()["recipients"] == ["a@x.com", "b@y.com"]


def test_put_rejects_invalid_and_too_many(world):
    c = client_for(world["owner"])
    assert c.put(url(world), {**DEFAULTS, "recipients": ["nope"]}, format="json").status_code == 400
    many = [f"u{i}@x.com" for i in range(11)]
    assert c.put(url(world), {**DEFAULTS, "recipients": many}, format="json").status_code == 400


def test_put_empty_list_allowed(world):
    r = client_for(world["owner"]).put(url(world), DEFAULTS, format="json")
    assert r.status_code == 200


def test_viewer_cannot_put(world):
    c = client_for(world["viewer"])
    assert c.put(url(world), DEFAULTS, format="json").status_code == 403
    assert c.get(url(world)).status_code == 200


def test_other_org_store_404(world):
    r = client_for(world["owner"]).get(url(world, "other_store"))
    assert r.status_code == 404


def test_put_rejects_huge_list(world):
    many = [f"u{i}@x.com" for i in range(51)]
    r = client_for(world["owner"]).put(url(world), {**DEFAULTS, "recipients": many}, format="json")
    assert r.status_code == 400
