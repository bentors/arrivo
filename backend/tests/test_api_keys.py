from typing import Any

import pytest
from django.db import IntegrityError, connection
from rest_framework.test import APIClient

from accounts.models import Membership, Role, User
from stores.crypto import decrypt
from stores.models import ApiKey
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


def url(w: dict[str, Any]) -> str:
    return f"/api/orgs/{w['org'].id}/stores/{w['store'].id}/api-keys/"


def test_create_returns_secret_once(world):
    c = client_for(world["owner"])
    r = c.post(url(world), {"label": "pdv"}, format="json")
    assert r.status_code == 201
    assert r["Cache-Control"] == "no-store"
    assert r.json()["secret"].startswith("sk_")
    assert r.json()["key_id"].startswith("ak_")
    r = c.get(url(world))
    assert r.status_code == 200
    assert len(r.json()) == 1
    assert "secret" not in r.content.decode()


def test_secret_is_encrypted_at_rest(world):
    secret = client_for(world["owner"]).post(url(world), {}, format="json").json()["secret"]
    with connection.cursor() as cur:
        cur.execute("select secret_encrypted from stores_apikey")
        raw = bytes(cur.fetchone()[0])
    assert secret.encode() not in raw
    assert decrypt(raw) == secret


def test_third_active_key_rejected(world):
    c = client_for(world["owner"])
    ids = [c.post(url(world), {}, format="json").json()["id"] for _ in range(2)]
    r = c.post(url(world), {}, format="json")
    assert r.status_code == 400
    assert r.json() == {"detail": "A store can have at most 2 active API keys."}
    assert c.post(f"{url(world)}{ids[0]}/revoke/").status_code == 200
    assert c.post(url(world), {}, format="json").status_code == 201


def test_revoke_is_idempotent(world):
    c = client_for(world["owner"])
    kid = c.post(url(world), {}, format="json").json()["id"]
    first = c.post(f"{url(world)}{kid}/revoke/")
    second = c.post(f"{url(world)}{kid}/revoke/")
    assert first.status_code == second.status_code == 200
    assert first.json()["revoked_at"] is not None
    assert first.json()["revoked_at"] == second.json()["revoked_at"]


def test_viewer_cannot_create_or_revoke(world):
    kid = client_for(world["owner"]).post(url(world), {}, format="json").json()["id"]
    c = client_for(world["viewer"])
    assert c.post(url(world), {}, format="json").status_code == 403
    assert c.post(f"{url(world)}{kid}/revoke/").status_code == 403
    assert c.get(url(world)).status_code == 200


def test_other_org_store_is_404(world):
    store_b = make_store(world["org_b"], "B")
    c = client_for(world["owner"])
    u = f"/api/orgs/{world['org'].id}/stores/{store_b.id}/api-keys/"
    assert c.get(u).status_code == 404
    assert c.post(u, {}, format="json").status_code == 404


def test_composite_fk_blocks_cross_org_key(world):
    with tenant_context(world["org_b"].id), pytest.raises(IntegrityError):
        ApiKey._base_manager.create(
            organization=world["org_b"],
            store=world["store"],
            key_id="ak_x",
            secret_encrypted=b"x",
        )
