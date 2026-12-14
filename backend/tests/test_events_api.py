import json
import time
from datetime import timedelta
from typing import Any
from unittest.mock import MagicMock

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from ingestion.auth import EventThrottle
from ingestion.models import InboundEvent
from ingestion.signing import sign
from stores.models import ApiKey
from tenancy.context import tenant_context
from tests.factories import make_api_key, make_org, make_store

pytestmark = pytest.mark.django_db

URL = "/api/v1/events"
CaptureCommit = Any  # pytest-django fixture, untyped


def valid_body(event_id: str = "evt_1") -> dict[str, Any]:
    return {
        "event_id": event_id,
        "type": "order.paid",
        "occurred_at": "2026-12-03T14:05:00-03:00",
        "order": {"external_id": "SS-1", "placed_at": "2026-12-03T13:58:00-03:00"},
    }


def post_event(
    client: APIClient,
    key: ApiKey,
    secret: str,
    body: dict[str, Any] | list[Any] | bytes,
    ts: int | None = None,
    sig: str | None = None,
    **extra: Any,
) -> Any:
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    stamp = str(int(time.time()) if ts is None else ts)
    return client.post(
        URL,
        data=raw,
        content_type="application/json",
        HTTP_X_ARRIVO_KEY_ID=key.key_id,
        HTTP_X_ARRIVO_TIMESTAMP=stamp,
        HTTP_X_ARRIVO_SIGNATURE=sig if sig is not None else sign(secret, stamp, raw),
        **extra,
    )


def rows(org_id: Any) -> list[InboundEvent]:
    with tenant_context(org_id):
        return list(InboundEvent.objects.all())


@pytest.fixture
def world() -> dict[str, Any]:
    org = make_org("A")
    store = make_store(org)
    key, secret = make_api_key(store)
    return {"org": org, "store": store, "key": key, "secret": secret, "client": APIClient()}


@pytest.fixture
def enqueue(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    mock = MagicMock()
    monkeypatch.setattr("ingestion.views.process_inbound_event.delay", mock)
    return mock


def test_valid_event_accepted(
    world: dict[str, Any], enqueue: MagicMock, django_capture_on_commit_callbacks: CaptureCommit
) -> None:
    with django_capture_on_commit_callbacks(execute=True):
        r = post_event(world["client"], world["key"], world["secret"], valid_body())
    assert r.status_code == 202
    assert r.json()["status"] == "pending"
    [ev] = rows(world["org"].id)
    assert ev.source == "api"
    assert ev.event_type == "order.paid"
    enqueue.assert_called_once_with(str(world["org"].id), ev.id)


def test_bad_signature_rejected(world: dict[str, Any]) -> None:
    r = post_event(
        world["client"], world["key"], world["secret"], valid_body(), sig="sha256=" + "0" * 64
    )
    assert r.status_code == 401
    assert r.json() == {"detail": "Invalid signature."}
    assert rows(world["org"].id) == []


def test_signature_with_wrong_secret_rejected(world: dict[str, Any]) -> None:
    _, other_secret = make_api_key(world["store"])
    r = post_event(world["client"], world["key"], other_secret, valid_body())
    assert r.status_code == 401
    assert rows(world["org"].id) == []


def test_unknown_key_rejected(world: dict[str, Any]) -> None:
    world["key"].key_id = "ak_nope"
    r = post_event(world["client"], world["key"], world["secret"], valid_body())
    assert r.status_code == 401
    assert r.json() == {"detail": "Invalid signature."}


def test_stale_timestamp_rejected(world: dict[str, Any], enqueue: MagicMock) -> None:
    now = int(time.time())
    for ts in (now - 301, now + 301):
        r = post_event(world["client"], world["key"], world["secret"], valid_body(), ts=ts)
        assert r.status_code == 401
        assert r.json() == {"detail": "Timestamp out of range."}
    fresh = int(time.time()) - 290  # recomputed: a slow runner must not drift past the window
    r = post_event(world["client"], world["key"], world["secret"], valid_body(), ts=fresh)
    assert r.status_code == 202


def test_non_numeric_timestamp_rejected(world: dict[str, Any]) -> None:
    raw = json.dumps(valid_body()).encode()
    r = world["client"].post(
        URL,
        data=raw,
        content_type="application/json",
        HTTP_X_ARRIVO_KEY_ID=world["key"].key_id,
        HTTP_X_ARRIVO_TIMESTAMP="abc",
        HTTP_X_ARRIVO_SIGNATURE=sign(world["secret"], "abc", raw),
    )
    assert r.status_code == 401
    assert r.json() == {"detail": "Timestamp out of range."}


def test_missing_headers_rejected(world: dict[str, Any]) -> None:
    r = world["client"].post(URL, data=valid_body(), format="json")
    assert r.status_code == 401
    assert r.headers["WWW-Authenticate"] == "ArrivoSignature"


def test_partial_headers_rejected(world: dict[str, Any]) -> None:
    r = world["client"].post(
        URL, data=valid_body(), format="json", HTTP_X_ARRIVO_KEY_ID=world["key"].key_id
    )
    assert r.status_code == 401
    assert r.json() == {"detail": "Missing signature headers."}


def test_revoked_key_rejected(world: dict[str, Any]) -> None:
    ApiKey._base_manager.filter(pk=world["key"].pk).update(revoked_at=timezone.now())
    r = post_event(world["client"], world["key"], world["secret"], valid_body())
    assert r.status_code == 401
    assert r.json() == {"detail": "Invalid signature."}
    assert rows(world["org"].id) == []


def test_duplicate_event_returns_original(
    world: dict[str, Any], enqueue: MagicMock, django_capture_on_commit_callbacks: CaptureCommit
) -> None:
    c, k, s = world["client"], world["key"], world["secret"]
    with django_capture_on_commit_callbacks(execute=True):
        first = post_event(c, k, s, valid_body())
        other = valid_body()
        other["type"] = "order.shipped"
        second = post_event(c, k, s, other)
    assert second.status_code == 200
    assert second.json() == first.json()
    assert len(rows(world["org"].id)) == 1
    assert enqueue.call_count == 1


def _processing_failed(world: dict[str, Any], enqueue: MagicMock) -> InboundEvent:
    post_event(world["client"], world["key"], world["secret"], valid_body())
    old = timezone.now() - timedelta(days=2)
    with tenant_context(world["org"].id):
        InboundEvent.objects.update(
            status="rejected", error="processing: failed", processed_at=old, received_at=old
        )
    enqueue.reset_mock()
    [ev] = rows(world["org"].id)
    return ev


def test_processing_failed_event_revived_by_resend(
    world: dict[str, Any], enqueue: MagicMock, django_capture_on_commit_callbacks: CaptureCommit
) -> None:
    before = _processing_failed(world, enqueue)
    body = valid_body()
    body["type"] = "order.shipped"
    with django_capture_on_commit_callbacks(execute=True):
        r = post_event(world["client"], world["key"], world["secret"], body)
    assert r.status_code == 202
    assert r.json() == {"id": before.id, "status": "pending", "error": None}
    [ev] = rows(world["org"].id)
    assert ev.status == "pending"
    assert ev.error is None
    assert ev.processed_at is None
    assert ev.event_type == "order.shipped"
    assert ev.payload["type"] == "order.shipped"
    assert ev.received_at > before.received_at
    enqueue.assert_called_once_with(str(world["org"].id), ev.id)


def test_validation_rejected_event_stays_final(world: dict[str, Any], enqueue: MagicMock) -> None:
    bad = valid_body()
    bad["type"] = "order.lost"
    first = post_event(world["client"], world["key"], world["secret"], bad)
    second = post_event(world["client"], world["key"], world["secret"], valid_body())
    assert second.status_code == 200
    assert second.json() == first.json()
    assert second.json()["status"] == "rejected"
    enqueue.assert_not_called()


def test_processing_failed_event_not_revived_by_invalid_resend(
    world: dict[str, Any], enqueue: MagicMock
) -> None:
    before = _processing_failed(world, enqueue)
    bad = valid_body()
    del bad["occurred_at"]
    r = post_event(world["client"], world["key"], world["secret"], bad)
    assert r.status_code == 200
    assert r.json() == {"id": before.id, "status": "rejected", "error": "processing: failed"}
    [ev] = rows(world["org"].id)
    assert (ev.status, ev.error, ev.payload, ev.received_at) == (
        before.status,
        before.error,
        before.payload,
        before.received_at,
    )
    enqueue.assert_not_called()


@pytest.mark.parametrize("offset", ["Z", "-03:00"])
def test_offset_timestamps_accepted(world: dict[str, Any], enqueue: MagicMock, offset: str) -> None:
    body = valid_body()
    body["occurred_at"] = f"2026-12-03T14:05:00{offset}"
    body["order"]["placed_at"] = f"2026-12-03T13:58:00{offset}"
    r = post_event(world["client"], world["key"], world["secret"], body)
    assert r.status_code == 202


def test_naive_occurred_at_rejected(world: dict[str, Any], enqueue: MagicMock) -> None:
    body = valid_body()
    body["occurred_at"] = "2026-12-03T14:05:00"
    r = post_event(world["client"], world["key"], world["secret"], body)
    assert r.status_code == 400
    assert r.json()["error"] == "occurred_at: naive_datetime"
    enqueue.assert_not_called()


def test_naive_placed_at_rejected(world: dict[str, Any], enqueue: MagicMock) -> None:
    body = valid_body()
    body["order"]["placed_at"] = "2026-12-03T13:58:00"
    r = post_event(world["client"], world["key"], world["secret"], body)
    assert r.status_code == 400
    assert r.json()["error"] == "order.placed_at: naive_datetime"
    [ev] = rows(world["org"].id)
    assert ev.occurred_at is not None  # the valid occurred_at is kept


def test_unknown_fields_stripped(world: dict[str, Any], enqueue: MagicMock) -> None:
    body = valid_body()
    body["customer"] = {"email": "ana@example.com"}
    body["order"]["customer_name"] = "Ana"
    post_event(world["client"], world["key"], world["secret"], body)
    [ev] = rows(world["org"].id)
    assert set(ev.payload) == {"event_id", "type", "occurred_at", "order"}
    assert set(ev.payload["order"]) == {"external_id", "placed_at", "tracking_code"}
    assert "ana@example.com" not in json.dumps(ev.payload)
    assert "Ana" not in json.dumps(ev.payload)


def test_invalid_event_rejected_with_reason(world: dict[str, Any], enqueue: MagicMock) -> None:
    body = valid_body()
    del body["occurred_at"]
    body["type"] = "order.lost"
    r = post_event(world["client"], world["key"], world["secret"], body)
    assert r.status_code == 400
    assert r.json()["status"] == "rejected"
    assert r.json()["error"] == "occurred_at: required; type: invalid_choice"
    [ev] = rows(world["org"].id)
    assert ev.status == "rejected"
    enqueue.assert_not_called()


def test_rejected_error_does_not_echo_input(world: dict[str, Any], enqueue: MagicMock) -> None:
    body = valid_body()
    body["type"] = "ana@example.com"
    post_event(world["client"], world["key"], world["secret"], body)
    [ev] = rows(world["org"].id)
    assert ev.status == "rejected"
    for field in ev._meta.concrete_fields:
        assert "ana@example.com" not in str(getattr(ev, field.attname))
    assert ev.event_type == ""


def test_rejected_event_keeps_valid_type(world: dict[str, Any], enqueue: MagicMock) -> None:
    body = valid_body()
    del body["occurred_at"]
    post_event(world["client"], world["key"], world["secret"], body)
    [ev] = rows(world["org"].id)
    assert ev.status == "rejected"
    assert ev.event_type == "order.paid"
    assert ev.occurred_at is None


def test_rejected_event_keeps_valid_occurred_at(world: dict[str, Any], enqueue: MagicMock) -> None:
    body = valid_body()
    body["type"] = "order.lost"
    post_event(world["client"], world["key"], world["secret"], body)
    [ev] = rows(world["org"].id)
    assert ev.event_type == ""
    assert ev.occurred_at is not None


def test_enqueue_failure_still_accepts(
    world: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    django_capture_on_commit_callbacks: CaptureCommit,
) -> None:
    monkeypatch.setattr(
        "ingestion.views.process_inbound_event.delay", MagicMock(side_effect=OSError("redis down"))
    )
    with django_capture_on_commit_callbacks(execute=True):
        r = post_event(world["client"], world["key"], world["secret"], valid_body())
    assert r.status_code == 202
    [ev] = rows(world["org"].id)
    assert ev.status == "pending"


@pytest.mark.parametrize(
    "body",
    [
        {"type": "order.paid"},
        {"event_id": "", "type": "order.paid"},
        {"event_id": 5},
        {"event_id": "x" * 101},
        {"event_id": "a\u0000b"},
        {"event_id": "   "},
        [1, 2],
        b"not json",
        rb'{"event_id": "evt_\ud800", "type": "order.paid"}',
    ],
)
def test_missing_event_id_not_stored(world: dict[str, Any], body: Any) -> None:
    r = post_event(world["client"], world["key"], world["secret"], body)
    assert r.status_code == 400
    assert r.json() == {"event_id": ["invalid"]}
    assert rows(world["org"].id) == []


def test_event_stored_under_key_store(world: dict[str, Any], enqueue: MagicMock) -> None:
    org_b = make_org("B")
    store_b = make_store(org_b)
    key_b, secret_b = make_api_key(store_b)
    post_event(world["client"], key_b, secret_b, valid_body())
    assert rows(world["org"].id) == []
    [ev] = rows(org_b.id)
    assert ev.store_id == store_b.id
    assert ev.organization_id == org_b.id


def test_events_throttled_per_key(
    world: dict[str, Any], enqueue: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(EventThrottle, "rate", "2/min", raising=False)
    c, k, s = world["client"], world["key"], world["secret"]
    assert post_event(c, k, s, valid_body("e1")).status_code == 202
    assert post_event(c, k, s, valid_body("e2")).status_code == 202
    assert post_event(c, k, s, valid_body("e3")).status_code == 429
    k2, s2 = make_api_key(world["store"])
    assert post_event(c, k2, s2, valid_body("e4")).status_code == 202


def _fail_auth(world: dict[str, Any], n: int, ip: str) -> None:
    for _ in range(n):
        r = post_event(
            world["client"],
            world["key"],
            world["secret"],
            valid_body(),
            sig="sha256=" + "0" * 64,
            REMOTE_ADDR=ip,
        )
        assert r.status_code == 401


def test_failed_auth_throttled_per_ip(world: dict[str, Any], enqueue: MagicMock) -> None:
    _fail_auth(world, 20, "10.0.0.1")
    r = post_event(
        world["client"], world["key"], world["secret"], valid_body(), REMOTE_ADDR="10.0.0.1"
    )
    assert r.status_code == 429


def test_failed_auth_throttle_is_per_ip(world: dict[str, Any], enqueue: MagicMock) -> None:
    _fail_auth(world, 20, "10.0.0.1")
    r = post_event(
        world["client"], world["key"], world["secret"], valid_body(), REMOTE_ADDR="10.0.0.2"
    )
    assert r.status_code == 202


def test_successful_requests_do_not_count(world: dict[str, Any], enqueue: MagicMock) -> None:
    for i in range(25):
        r = post_event(world["client"], world["key"], world["secret"], valid_body(f"e{i}"))
        assert r.status_code == 202


def test_last_used_at_updated(world: dict[str, Any], enqueue: MagicMock) -> None:
    assert world["key"].last_used_at is None
    post_event(world["client"], world["key"], world["secret"], valid_body())
    assert ApiKey._base_manager.get(pk=world["key"].pk).last_used_at is not None


def test_last_used_at_not_rewritten_within_a_minute(
    world: dict[str, Any], enqueue: MagicMock
) -> None:
    recent = timezone.now() - timedelta(seconds=30)
    ApiKey._base_manager.filter(pk=world["key"].pk).update(last_used_at=recent)
    post_event(world["client"], world["key"], world["secret"], valid_body())
    assert ApiKey._base_manager.get(pk=world["key"].pk).last_used_at == recent


def test_no_csrf_token_needed(world: dict[str, Any], enqueue: MagicMock) -> None:
    r = post_event(APIClient(enforce_csrf_checks=True), world["key"], world["secret"], valid_body())
    assert r.status_code == 202


def test_event_id_is_stripped(world: dict[str, Any], enqueue: MagicMock) -> None:
    post_event(world["client"], world["key"], world["secret"], valid_body(" evt_1 "))
    [ev] = rows(world["org"].id)
    assert ev.external_event_id == "evt_1"
    assert ev.payload["event_id"] == "evt_1"


@pytest.mark.parametrize("digits", [400, 5000])
def test_oversized_timestamp_rejected(world: dict[str, Any], digits: int) -> None:
    raw = json.dumps(valid_body()).encode()
    ts = "9" * digits
    r = world["client"].post(
        URL,
        data=raw,
        content_type="application/json",
        HTTP_X_ARRIVO_KEY_ID=world["key"].key_id,
        HTTP_X_ARRIVO_TIMESTAMP=ts,
        HTTP_X_ARRIVO_SIGNATURE=sign(world["secret"], ts, raw),
    )
    assert r.status_code == 401
    assert r.json() == {"detail": "Timestamp out of range."}
