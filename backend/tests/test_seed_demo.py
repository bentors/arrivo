from datetime import datetime
from typing import Any

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.demo import VIEWER_EMAIL, VIEWER_PASSWORD
from accounts.management.commands import seed_demo
from accounts.models import Membership, Organization, Role, User
from accounts.tasks import reset_demo
from orders.models import Order
from sla.models import ClockStatus, StageClock
from stores.models import Store
from tenancy.context import tenant_context
from tests.factories import make_org, make_store

pytestmark = pytest.mark.django_db


def test_seed_demo() -> None:
    with pytest.raises(CommandError, match="DEBUG"):
        call_command("seed_demo")  # DEBUG is off under pytest
    call_command("seed_demo", force=True)
    org = Organization.objects.get(name="Loja Demo")
    with tenant_context(org.id):
        total = Order.objects.count()
        statuses = set(StageClock.objects.values_list("status", flat=True))
    assert 150 <= total <= 200
    assert {ClockStatus.MET, ClockStatus.BREACHED, ClockStatus.MISSED} <= statuses
    with pytest.raises(CommandError, match="--reset"):
        call_command("seed_demo", force=True)
    call_command("seed_demo", force=True, reset=True)
    org = Organization.objects.get(name="Loja Demo")  # exactly one
    with tenant_context(org.id):
        assert Order.objects.count() == total


def test_reset_touches_only_the_demo_org() -> None:
    other = [make_org("Loja Demo"), make_org("Outra Loja")]  # no demo owner
    for org in other:
        store = make_store(org)
        with tenant_context(org.id):
            Order.objects.create(
                organization=org,
                store=store,
                external_id="X-1",
                current_stage="placed",
                placed_at=timezone.now(),
            )
    call_command("seed_demo", force=True)
    call_command("seed_demo", force=True, reset=True)
    for org in other:
        with tenant_context(org.id):
            assert Order.objects.filter(external_id="X-1").count() == 1


@pytest.mark.parametrize(
    "now",
    [
        datetime(2026, 12, 5, 12, 0, tzinfo=seed_demo.TZ),  # Saturday
        datetime(2026, 12, 6, 12, 0, tzinfo=seed_demo.TZ),  # Sunday
        datetime(2026, 10, 12, 12, 0, tzinfo=seed_demo.TZ),  # Monday, national holiday
    ],
)
def test_seed_demo_on_non_business_days(monkeypatch: pytest.MonkeyPatch, now: datetime) -> None:
    # no open clock can be "at risk" on a day off: the seed must not need one
    monkeypatch.setattr(seed_demo, "_now", lambda: now)
    call_command("seed_demo", force=True)
    with tenant_context(Organization.objects.get(name="Loja Demo").id):
        assert Order.objects.count() >= 150


def _login(email: str, password: str) -> tuple[APIClient, int]:
    client = APIClient()
    r = client.post("/api/auth/login/", {"email": email, "password": password}, format="json")
    return client, r.status_code


def test_seed_creates_viewer() -> None:
    call_command("seed_demo", force=True)
    _, status = _login(VIEWER_EMAIL, VIEWER_PASSWORD)
    assert status == 200
    for _ in range(2):  # the second pass is a --reset
        viewer = User.objects.get(email=VIEWER_EMAIL)
        memberships = Membership.objects.filter(user=viewer)
        assert [(m.organization.name, m.role) for m in memberships] == [("Loja Demo", Role.VIEWER)]
        call_command("seed_demo", force=True, reset=True)
    assert User.objects.filter(email=VIEWER_EMAIL).count() == 1
    assert Membership.objects.filter(role=Role.VIEWER).count() == 1


def test_viewer_cannot_write() -> None:
    call_command("seed_demo", force=True)
    org = Organization.objects.get(name="Loja Demo")
    with tenant_context(org.id):
        store_id = Store.objects.first().id  # type: ignore[union-attr]
    client, _ = _login(VIEWER_EMAIL, VIEWER_PASSWORD)
    base = f"/api/orgs/{org.id}"
    sla = f"{base}/stores/{store_id}/sla-policy/"
    assert client.put(sla, {"handling": 3, "transit": 4}, format="json").status_code == 403
    assert client.post(f"{base}/stores/{store_id}/api-keys/", {}, format="json").status_code == 403
    assert client.post(f"{base}/invites/", {"role": "member"}, format="json").status_code == 403


def test_reset_demo_task_disabled_by_default(settings: Any) -> None:
    settings.DEMO_RESET = False
    reset_demo()
    assert not Organization.objects.filter(name="Loja Demo").exists()


def test_reset_demo_task_recreates_with_unknown_owner_password(settings: Any) -> None:
    settings.DEMO_RESET = True
    reset_demo()
    reset_demo()
    assert Organization.objects.filter(name="Loja Demo").count() == 1
    assert _login("demo@arrivo.local", "demo-arrivo-123")[1] == 400
    assert _login(VIEWER_EMAIL, VIEWER_PASSWORD)[1] == 200


def test_reset_demo_task_does_not_print_the_owner_password(
    settings: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    settings.DEMO_RESET = True
    monkeypatch.setattr("accounts.tasks.secrets.token_urlsafe", lambda n: "s3cret-owner-pw")
    reset_demo()
    out, err = capsys.readouterr()
    assert "s3cret-owner-pw" not in out + err


def test_seed_without_password_outside_debug_is_random_and_unprinted(
    settings: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    settings.DEBUG = False
    call_command("seed_demo", force=True)
    out = capsys.readouterr().out
    assert _login("demo@arrivo.local", "demo-arrivo-123")[1] == 400
    assert "demo@arrivo.local" not in out


def test_seed_without_password_in_debug_uses_the_dev_default(
    settings: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    settings.DEBUG = True
    call_command("seed_demo")
    assert _login("demo@arrivo.local", "demo-arrivo-123")[1] == 200
    assert "demo@arrivo.local / demo-arrivo-123" in capsys.readouterr().out
