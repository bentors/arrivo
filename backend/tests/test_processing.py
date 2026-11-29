import json
import time
from datetime import datetime
from typing import Any

import pytest
from django.utils.dateparse import parse_datetime
from rest_framework.test import APIClient

from ingestion.models import InboundEvent, Status
from ingestion.signing import sign
from ingestion.tasks import process_inbound_event
from orders.models import Order, OrderEvent
from sla.models import StageClock
from tenancy.context import tenant_context
from tests.factories import make_api_key, make_org, make_store

pytestmark = pytest.mark.django_db

PLACED = "2026-12-03T08:00:00+00:00"


@pytest.fixture
def world() -> dict[str, Any]:
    org = make_org("A")
    return {"org": org, "store": make_store(org)}


def make_event(
    world: dict[str, Any],
    event_id: str,
    type_: str,
    at: str,
    tracking: str | None = None,
    status: str = Status.PENDING,
) -> InboundEvent:
    payload = {
        "event_id": event_id,
        "type": type_,
        "occurred_at": at,
        "order": {"external_id": "SS-1", "placed_at": PLACED, "tracking_code": tracking},
    }
    with tenant_context(world["org"].id):
        event: InboundEvent = InboundEvent.objects.create(
            organization=world["org"],
            store=world["store"],
            source="api",
            external_event_id=event_id,
            event_type=type_,
            occurred_at=parse_datetime(at),
            payload=payload,
            status=status,
        )
    return event


def run(world: dict[str, Any], event: InboundEvent) -> None:
    process_inbound_event(str(world["org"].id), event.id)


def order_of(world: dict[str, Any]) -> tuple[Order, list[str]]:
    with tenant_context(world["org"].id):
        order = Order.objects.get()
        timeline = list(order.events.order_by("occurred_at").values_list("type", flat=True))
    return order, timeline


def test_first_event_creates_order(world: dict[str, Any]) -> None:
    ev = make_event(world, "e1", "order.paid", "2026-12-03T09:00:00+00:00")
    run(world, ev)
    order, timeline = order_of(world)
    assert order.current_stage == "paid"
    assert order.placed_at == parse_datetime(PLACED)
    assert order.store_id == world["store"].id
    assert timeline == ["order.paid"]
    with tenant_context(world["org"].id):
        ev = InboundEvent.objects.get(id=ev.id)
        assert OrderEvent.objects.get().inbound_event_id == ev.id
    assert ev.status == Status.PROCESSED
    assert isinstance(ev.processed_at, datetime)


def test_out_of_order_events_never_move_back(world: dict[str, Any]) -> None:
    run(world, make_event(world, "e1", "order.shipped", "2026-12-03T10:00:00+00:00"))
    run(world, make_event(world, "e2", "order.paid", "2026-12-03T09:00:00+00:00"))
    order, timeline = order_of(world)
    assert order.current_stage == "shipped"
    assert timeline == ["order.paid", "order.shipped"]


def test_duplicate_stage_events_both_recorded(world: dict[str, Any]) -> None:
    run(world, make_event(world, "e1", "order.shipped", "2026-12-03T10:00:00+00:00"))
    run(world, make_event(world, "e2", "order.shipped", "2026-12-03T11:00:00+00:00"))
    order, timeline = order_of(world)
    assert order.current_stage == "shipped"
    assert timeline == ["order.shipped", "order.shipped"]


def test_tracking_code_kept_when_null(world: dict[str, Any]) -> None:
    run(world, make_event(world, "e1", "order.shipped", "2026-12-03T10:00:00+00:00", "BR123"))
    run(world, make_event(world, "e2", "order.delivered", "2026-12-03T11:00:00+00:00", None))
    assert order_of(world)[0].tracking_code == "BR123"
    run(world, make_event(world, "e3", "order.delivered", "2026-12-03T12:00:00+00:00", "BR999"))
    assert order_of(world)[0].tracking_code == "BR999"


def test_tracking_code_from_older_event_does_not_override(world: dict[str, Any]) -> None:
    run(world, make_event(world, "e1", "order.shipped", "2026-12-03T11:00:00+00:00", "BR222"))
    run(world, make_event(world, "e2", "order.shipped", "2026-12-03T10:00:00+00:00", "BR111"))
    assert order_of(world)[0].tracking_code == "BR222"


def test_processing_twice_creates_one_order_event(world: dict[str, Any]) -> None:
    ev = make_event(world, "e1", "order.paid", "2026-12-03T09:00:00+00:00")
    run(world, ev)
    run(world, ev)
    assert order_of(world)[1] == ["order.paid"]


def test_rejected_event_not_processed(world: dict[str, Any]) -> None:
    ev = make_event(world, "e1", "", "2026-12-03T09:00:00+00:00", status=Status.REJECTED)
    run(world, ev)
    with tenant_context(world["org"].id):
        assert Order.objects.count() == 0
        assert InboundEvent.objects.get(id=ev.id).status == Status.REJECTED


def test_processing_creates_stage_clock(world: dict[str, Any]) -> None:
    run(world, make_event(world, "e1", "order.paid", "2026-12-03T09:00:00+00:00"))
    with tenant_context(world["org"].id):
        assert list(StageClock.objects.values_list("stage", flat=True)) == ["handling"]


def test_end_to_end_via_endpoint(
    world: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    django_capture_on_commit_callbacks: Any,
) -> None:
    # Eager settings overrides do not reach the configured Celery app: run the task inline.
    monkeypatch.setattr(
        "ingestion.views.process_inbound_event.delay",
        lambda org_id, event_id: process_inbound_event(org_id, event_id),
    )
    key, secret = make_api_key(world["store"])
    raw = json.dumps(
        {
            "event_id": "evt_1",
            "type": "order.paid",
            "occurred_at": "2026-12-03T14:05:00-03:00",
            "order": {"external_id": "SS-9", "placed_at": "2026-12-03T13:58:00-03:00"},
        }
    ).encode()
    stamp = str(int(time.time()))
    with django_capture_on_commit_callbacks(execute=True):
        r = APIClient().post(
            "/api/v1/events",
            data=raw,
            content_type="application/json",
            HTTP_X_ARRIVO_KEY_ID=key.key_id,
            HTTP_X_ARRIVO_TIMESTAMP=stamp,
            HTTP_X_ARRIVO_SIGNATURE=sign(secret, stamp, raw),
        )
    assert r.status_code == 202
    with tenant_context(world["org"].id):
        assert Order.objects.get().external_id == "SS-9"
        assert InboundEvent.objects.get().status == Status.PROCESSED
