from datetime import datetime

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.utils import timezone

from accounts.management.commands import seed_demo
from accounts.models import Organization
from orders.models import Order
from sla.models import ClockStatus, StageClock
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
