from datetime import timedelta
from typing import Any
from unittest.mock import patch

import pytest
from django.conf import settings
from django.utils import timezone

from ingestion.models import InboundEvent, Status
from ingestion.tasks import purge_old_events, requeue_pending_events
from orders.models import OrderEvent
from tenancy.context import tenant_context
from tests.factories import make_org, make_store
from tests.test_processing import make_event, run

pytestmark = pytest.mark.django_db


def world_for(name: str) -> dict[str, Any]:
    org = make_org(name)
    return {"org": org, "store": make_store(org)}


def age(world: dict[str, Any], event: InboundEvent, delta: timedelta) -> None:
    with tenant_context(world["org"].id):
        InboundEvent.objects.filter(pk=event.pk).update(received_at=timezone.now() - delta)


def test_requeue_only_stale_pending() -> None:
    a, b = world_for("A"), world_for("B")
    stale = []
    for i, w in enumerate((a, b)):
        old = make_event(w, f"old{i}", "order.paid", "2026-12-03T09:00:00+00:00")
        fresh = make_event(w, f"new{i}", "order.paid", "2026-12-03T09:00:00+00:00")
        done = make_event(
            w, f"done{i}", "order.paid", "2026-12-03T09:00:00+00:00", status=Status.PROCESSED
        )
        age(w, old, timedelta(minutes=6))
        age(w, fresh, timedelta(minutes=1))
        age(w, done, timedelta(minutes=6))
        stale.append((str(w["org"].id), old.id))
    with patch("ingestion.tasks.process_inbound_event.delay") as delay:
        assert requeue_pending_events() == 2
    assert sorted(c.args for c in delay.call_args_list) == sorted(stale)


def test_requeue_rejects_events_pending_too_long() -> None:
    w = world_for("A")
    dead = make_event(w, "dead", "order.paid", "2026-12-03T09:00:00+00:00")
    live = make_event(w, "live", "order.paid", "2026-12-03T09:00:00+00:00")
    age(w, dead, timedelta(hours=25))
    age(w, live, timedelta(minutes=6))
    with patch("ingestion.tasks.process_inbound_event.delay") as delay:
        assert requeue_pending_events() == 1
    assert [c.args for c in delay.call_args_list] == [(str(w["org"].id), live.id)]
    with tenant_context(w["org"].id):
        dead.refresh_from_db()
        live.refresh_from_db()
    assert (dead.status, dead.error) == (Status.REJECTED, "processing: failed")
    assert dead.processed_at is not None
    assert live.status == Status.PENDING


def test_purge_old_finished_events() -> None:
    w = world_for("A")
    cases = [
        ("p91", Status.PROCESSED, 91, True),
        ("r91", Status.REJECTED, 91, True),
        ("p89", Status.PROCESSED, 89, False),
        ("n91", Status.PENDING, 91, False),
    ]
    for eid, status, days, _ in cases:
        ev = make_event(w, eid, "order.paid", "2026-12-03T09:00:00+00:00", status=status)
        age(w, ev, timedelta(days=days))
    assert purge_old_events() == 2
    with tenant_context(w["org"].id):
        kept = set(InboundEvent.objects.values_list("external_event_id", flat=True))
    assert kept == {"p89", "n91"}


def test_retention_keeps_order_events() -> None:
    w = world_for("A")
    ev = make_event(w, "e1", "order.paid", "2026-12-03T09:00:00+00:00")
    run(w, ev)
    age(w, ev, timedelta(days=91))
    assert purge_old_events() == 1
    with tenant_context(w["org"].id):
        oe = OrderEvent.objects.get()
    assert oe.inbound_event_id is None
    assert oe.organization_id == w["org"].id


def test_beat_schedule_registered() -> None:
    tasks = {e["task"] for e in settings.CELERY_BEAT_SCHEDULE.values()}
    assert {"ingestion.tasks.requeue_pending_events", "ingestion.tasks.purge_old_events"} <= tasks
