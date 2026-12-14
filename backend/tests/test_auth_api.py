import re
from typing import Any

import pytest
from django.core import mail
from django.utils.http import urlsafe_base64_encode
from rest_framework.test import APIClient

from tests.factories import make_org, make_user

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _eager_celery():
    from config import celery_app

    celery_app.conf.task_always_eager = True
    yield
    celery_app.conf.task_always_eager = False


PW = "Str0ng-pass-phrase!"


def reset_uid_token() -> tuple[str, str]:
    m = re.search(r"/reset-password/([^/\s]+)/([^/\s]+)", str(mail.outbox[0].body))
    assert m
    return m[1], m[2]


def login(client: APIClient, email: str = "u@x.com", password: str = PW) -> Any:
    return client.post("/api/auth/login/", {"email": email, "password": password}, format="json")


def test_csrf_endpoint_sets_cookie():
    r = APIClient().get("/api/auth/csrf/")
    assert r.status_code == 204
    assert "csrftoken" in r.cookies


def test_login_without_csrf_token_is_rejected():
    make_user(password=PW)
    assert login(APIClient(enforce_csrf_checks=True)).status_code == 403


def test_login_with_csrf_token_succeeds():
    make_user(password=PW)
    client = APIClient(enforce_csrf_checks=True)
    token = client.get("/api/auth/csrf/").cookies["csrftoken"].value
    r = client.post(
        "/api/auth/login/",
        {"email": "u@x.com", "password": PW},
        format="json",
        HTTP_X_CSRFTOKEN=token,
    )
    assert r.status_code == 200
    assert r.json()["email"] == "u@x.com"
    assert "sessionid" in r.cookies


def test_login_is_case_insensitive_on_email():
    make_user(password=PW)
    assert login(APIClient(), "U@X.com").status_code == 200


def test_login_wrong_password_returns_400():
    make_user(password=PW)
    r = login(APIClient(), password="nope")
    assert r.status_code == 400
    assert r.json() == {"detail": "Invalid email or password."}


def test_login_is_throttled():
    make_user(password=PW)
    client = APIClient()
    codes = [login(client, password="nope").status_code for _ in range(11)]
    assert codes[:10] == [400] * 10
    assert codes[10] == 429


def test_me_requires_auth():
    assert APIClient().get("/api/auth/me/").status_code == 403


def test_me_lists_memberships():
    user = make_user(password=PW)
    org = make_org("Acme", owner=user)
    client = APIClient()
    login(client)
    r = client.get("/api/auth/me/")
    assert r.status_code == 200
    assert r.json() == {
        "id": str(user.id),
        "email": "u@x.com",
        "memberships": [{"organization": {"id": str(org.id), "name": "Acme"}, "role": "owner"}],
    }


def test_logout_ends_session():
    make_user(password=PW)
    client = APIClient()
    login(client)
    assert client.get("/api/auth/me/").status_code == 200
    assert client.post("/api/auth/logout/").status_code == 204
    assert client.get("/api/auth/me/").status_code == 403


def test_logout_with_expired_session_returns_204():
    client = APIClient(enforce_csrf_checks=True)
    token = client.get("/api/auth/csrf/").cookies["csrftoken"].value
    assert client.post("/api/auth/logout/", HTTP_X_CSRFTOKEN=token).status_code == 204


def test_password_reset_enqueue_failure_does_not_fail_response(
    django_capture_on_commit_callbacks, monkeypatch
):
    make_user(password=PW)

    def boom(*args: Any, **kwargs: Any) -> None:
        raise RuntimeError("broker down")

    monkeypatch.setattr("accounts.views.send_password_reset_email.delay", boom)
    with django_capture_on_commit_callbacks(execute=True):
        r = APIClient().post("/api/auth/password-reset/", {"email": "u@x.com"}, format="json")
    assert r.status_code == 204


def test_password_reset_unknown_email_returns_204_and_sends_nothing(
    django_capture_on_commit_callbacks,
):
    with django_capture_on_commit_callbacks(execute=True):
        r = APIClient().post("/api/auth/password-reset/", {"email": "no@x.com"}, format="json")
    assert r.status_code == 204
    assert len(mail.outbox) == 0


def test_password_reset_full_flow(django_capture_on_commit_callbacks):
    make_user(password=PW)
    client = APIClient()
    with django_capture_on_commit_callbacks(execute=True):
        r = client.post("/api/auth/password-reset/", {"email": "U@x.com"}, format="json")
    assert r.status_code == 204
    assert len(mail.outbox) == 1
    assert mail.outbox[0].subject == "Redefinição de senha do Arrivo"
    uid, token = reset_uid_token()
    body = {"uid": uid, "token": token, "new_password": "An0ther-strong-pass!"}
    assert client.post("/api/auth/password-reset/confirm/", body, format="json").status_code == 204
    assert login(client, password="An0ther-strong-pass!").status_code == 200
    assert client.post("/api/auth/password-reset/confirm/", body, format="json").status_code == 400


def test_password_reset_confirm_rejects_weak_password(django_capture_on_commit_callbacks):
    make_user(password=PW)
    client = APIClient()
    with django_capture_on_commit_callbacks(execute=True):
        client.post("/api/auth/password-reset/", {"email": "u@x.com"}, format="json")
    uid, token = reset_uid_token()
    body = {"uid": uid, "token": token, "new_password": "123"}
    assert client.post("/api/auth/password-reset/confirm/", body, format="json").status_code == 400


def test_password_reset_confirm_garbage_uid_returns_400():
    body = {"uid": urlsafe_base64_encode(b"abc"), "token": "x", "new_password": PW}
    r = APIClient().post("/api/auth/password-reset/confirm/", body, format="json")
    assert r.status_code == 400


def test_login_inactive_user_returns_400():
    user = make_user(password=PW)
    user.is_active = False
    user.save()
    assert login(APIClient()).status_code == 400


@pytest.mark.parametrize("email", ["demo@arrivo.local", "visitante@arrivo.invalid"])
def test_password_reset_skips_demo_users(django_capture_on_commit_callbacks, monkeypatch, email):
    make_user(email, password=PW)
    calls: list[str] = []
    monkeypatch.setattr("accounts.views.send_password_reset_email.delay", calls.append)
    with django_capture_on_commit_callbacks(execute=True):
        r = APIClient().post("/api/auth/password-reset/", {"email": email}, format="json")
    assert r.status_code == 204
    assert calls == []
