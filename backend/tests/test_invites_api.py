from datetime import timedelta
from typing import Any

import pytest
from django.conf import settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.demo import DEMO_EMAIL, VIEWER_EMAIL
from accounts.models import Invite, Membership, Organization, Role, User, invite_url
from tests.factories import make_org, make_user

pytestmark = pytest.mark.django_db

PW = "Str0ng-pass-phrase!"


def client_for(user: User) -> APIClient:
    c = APIClient()
    c.force_login(user)
    return c


def accept(client: APIClient, token: str, **extra: Any) -> Any:
    return client.post("/api/invites/accept/", {"token": token, **extra}, format="json")


def test_lookup_new_org_invite():
    _, token = Invite.issue(organization=None, role=Role.OWNER, created_by=None)
    r = APIClient().post("/api/invites/lookup/", {"token": token}, format="json")
    assert r.status_code == 200
    assert r.json() == {"organization_name": None, "role": "owner"}


def test_lookup_unknown_and_expired_and_used():
    c = APIClient()
    assert c.post("/api/invites/lookup/", {"token": "nope"}, format="json").status_code == 404
    inv, token = Invite.issue(organization=None, role=Role.OWNER, created_by=None)
    inv.expires_at = timezone.now() - timedelta(seconds=1)
    inv.save()
    r = c.post("/api/invites/lookup/", {"token": token}, format="json")
    assert (r.status_code, r.json()) == (410, {"detail": "Invite expired."})
    inv.expires_at = timezone.now() + timedelta(days=1)
    inv.used_at = timezone.now()
    inv.save()
    r = c.post("/api/invites/lookup/", {"token": token}, format="json")
    assert (r.status_code, r.json()) == (410, {"detail": "Invite already used."})


def test_accept_new_org_creates_user_org_and_owner():
    _, token = Invite.issue(organization=None, role=Role.OWNER, created_by=None)
    c = APIClient()
    r = accept(c, token, email="New@X.com", password=PW, organization_name="Acme")
    assert r.status_code == 200
    assert r.json()["email"] == "new@x.com"
    me = c.get("/api/auth/me/").json()
    assert [(m["organization"]["name"], m["role"]) for m in me["memberships"]] == [
        ("Acme", "owner")
    ]


def test_accept_new_org_requires_organization_name():
    _, token = Invite.issue(organization=None, role=Role.OWNER, created_by=None)
    r = accept(APIClient(), token, email="n@x.com", password=PW)
    assert r.status_code == 400
    assert not User.objects.filter(email="n@x.com").exists()


def test_accept_anonymous_requires_valid_password():
    _, token = Invite.issue(organization=None, role=Role.OWNER, created_by=None)
    c = APIClient()
    assert accept(c, token, organization_name="A").status_code == 400
    r = accept(c, token, email="n@x.com", password="123", organization_name="A")
    assert r.status_code == 400
    assert not User.objects.filter(email="n@x.com").exists()


def test_accept_join_existing_org_as_new_user():
    org = make_org("A", make_user("o@x.com"))
    _, token = Invite.issue(organization=org, role=Role.MEMBER, created_by=None)
    r = accept(APIClient(), token, email="n@x.com", password=PW)
    assert r.status_code == 200
    m = Membership.objects.get(user__email="n@x.com")
    assert (m.organization_id, m.role) == (org.id, "member")


def test_accept_join_existing_org_as_logged_in_user():
    org = make_org("A", make_user("o@x.com"))
    user = make_user("v@x.com")
    _, token = Invite.issue(organization=org, role=Role.VIEWER, created_by=None)
    r = accept(client_for(user), token)
    assert r.status_code == 200
    assert Membership.objects.get(user=user, organization=org).role == "viewer"


def test_accept_expired_returns_410():
    inv, token = Invite.issue(organization=None, role=Role.OWNER, created_by=None)
    inv.expires_at = timezone.now() - timedelta(seconds=1)
    inv.save()
    r = accept(APIClient(), token, email="n@x.com", password=PW, organization_name="A")
    assert (r.status_code, r.json()) == (410, {"detail": "Invite expired."})


def test_accept_unknown_returns_404():
    assert accept(APIClient(), "nope", email="n@x.com", password=PW).status_code == 404


def test_accept_reused_returns_410():
    org = make_org("A", make_user("o@x.com"))
    _, token = Invite.issue(organization=org, role=Role.MEMBER, created_by=None)
    assert accept(APIClient(), token, email="a@x.com", password=PW).status_code == 200
    count = Membership.objects.count()
    r = accept(APIClient(), token, email="b@x.com", password=PW)
    assert (r.status_code, r.json()) == (410, {"detail": "Invite already used."})
    assert Membership.objects.count() == count
    assert not User.objects.filter(email="b@x.com").exists()


def test_accept_existing_email_anonymous_returns_400():
    make_user("taken@x.com")
    _, token = Invite.issue(organization=None, role=Role.OWNER, created_by=None)
    r = accept(APIClient(), token, email="Taken@x.com", password=PW, organization_name="A")
    assert (r.status_code, r.json()) == (400, {"detail": "Email already registered. Log in first."})


def test_accept_already_member_returns_409():
    user = make_user("o@x.com")
    org = make_org("A", user)
    _, token = Invite.issue(organization=org, role=Role.MEMBER, created_by=None)
    r = accept(client_for(user), token)
    assert r.status_code == 409
    assert Invite.objects.get(organization=org).used_at is None


def test_owner_creates_invite_url():
    owner = make_user("o@x.com")
    org = make_org("A", owner)
    r = client_for(owner).post(f"/api/orgs/{org.id}/invites/", {"role": "member"}, format="json")
    assert r.status_code == 201
    url = r.json()["url"]
    assert url.startswith(settings.FRONTEND_URL + "/invite/")
    assert r.json()["expires_at"]
    token = url.rsplit("/", 1)[1]
    assert url == invite_url(token)
    assert accept(APIClient(), token, email="n@x.com", password=PW).status_code == 200
    assert Membership.objects.get(user__email="n@x.com").role == "member"


def test_create_invite_rejects_bad_role():
    owner = make_user("o@x.com")
    org = make_org("A", owner)
    r = client_for(owner).post(f"/api/orgs/{org.id}/invites/", {"role": "root"}, format="json")
    assert r.status_code == 400


@pytest.mark.parametrize("role", [Role.MEMBER, Role.VIEWER])
def test_member_and_viewer_cannot_create_invites(role: Role) -> None:
    org = make_org("A", make_user("o@x.com"))
    user = make_user("m@x.com")
    Membership.objects.create(user=user, organization=org, role=role)
    r = client_for(user).post(f"/api/orgs/{org.id}/invites/", {"role": "member"}, format="json")
    assert r.status_code == 403


def test_accept_requires_csrf():
    _, token = Invite.issue(organization=None, role=Role.OWNER, created_by=None)
    c = APIClient(enforce_csrf_checks=True)
    r = accept(c, token, email="n@x.com", password=PW, organization_name="A")
    assert r.status_code == 403


def test_lookup_requires_csrf() -> None:
    _, token = Invite.issue(organization=None, role=Role.OWNER, created_by=None)
    c = APIClient(enforce_csrf_checks=True)
    assert c.post("/api/invites/lookup/", {"token": token}, format="json").status_code == 403


def test_owner_of_other_org_cannot_create_invite() -> None:
    owner_a = make_user("a@x.com")
    make_org("A", owner_a)
    org_b = make_org("B", make_user("b@x.com"))
    r = client_for(owner_a).post(
        f"/api/orgs/{org_b.id}/invites/", {"role": "member"}, format="json"
    )
    assert r.status_code == 404


def test_logged_in_accept_ignores_body_credentials() -> None:
    org = make_org("A", make_user("o@x.com"))
    make_user("other@x.com")
    me = make_user("me@x.com")
    _, token = Invite.issue(organization=org, role=Role.MEMBER, created_by=None)
    before = User.objects.count()
    r = accept(client_for(me), token, email="other@x.com", password=PW)
    assert r.status_code == 200
    assert Membership.objects.get(organization=org, role="member").user_id == me.id
    assert User.objects.count() == before


@pytest.mark.parametrize(
    ("path", "params"),
    [
        ("/api/auth/login/", {"password"}),
        ("/api/auth/password-reset/confirm/", {"new_password", "token"}),
        ("/api/invites/lookup/", {"token"}),
        ("/api/invites/accept/", {"password", "token"}),
    ],
)
def test_sensitive_post_parameters_on_auth_views(path: str, params: set[str]) -> None:
    from django.urls import resolve
    from rest_framework.test import APIRequestFactory

    request = APIRequestFactory().post(path, {}, format="json")
    resolve(path).func(request)
    assert set(request.sensitive_post_parameters) == params  # type: ignore[attr-defined]


@pytest.mark.parametrize("email", [DEMO_EMAIL, VIEWER_EMAIL])
def test_demo_accounts_cannot_accept_invites(email):
    user = make_user(email)
    org = make_org()
    _, t1 = Invite.issue(organization=org, role=Role.VIEWER, created_by=None)
    members = Membership.objects.count()
    assert accept(client_for(user), t1).status_code == 403
    assert Membership.objects.count() == members
    _, t2 = Invite.issue(organization=None, role=Role.OWNER, created_by=None)
    orgs = Organization.objects.count()
    assert accept(client_for(user), t2, organization_name="X").status_code == 403
    assert Organization.objects.count() == orgs
