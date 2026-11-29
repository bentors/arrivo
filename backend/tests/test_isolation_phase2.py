from uuid import UUID

import pytest
from django.db import IntegrityError, connection, transaction

from accounts.models import Organization
from stores.models import Store
from tenancy.context import tenant_context

from .factories import make_org, make_store

pytestmark = pytest.mark.django_db


def count(sql: str, *params: UUID) -> int:
    with connection.cursor() as cur:
        cur.execute(sql, list(params))
        row = cur.fetchone()
    assert row is not None
    return int(row[0])


def _insert_order(org: Organization, store: Store) -> int:
    with connection.cursor() as cur:
        cur.execute(
            "insert into orders_order (organization_id, store_id, external_id, current_stage,"
            " placed_at, created_at, updated_at)"
            " values (%s, %s, 'o1', 'placed', now(), now(), now())"
            " returning id",
            [org.id, store.id],
        )
        row = cur.fetchone()
        assert row is not None
        return int(row[0])


def _insert_inbound(org: Organization, store: Store) -> int:
    with connection.cursor() as cur:
        cur.execute(
            "insert into ingestion_inboundevent (organization_id, store_id, source,"
            " external_event_id, event_type, payload, status, received_at)"
            " values (%s, %s, 'api', 'e1', 'order.created', '{}', 'processed', now())"
            " returning id",
            [org.id, store.id],
        )
        row = cur.fetchone()
        assert row is not None
        return int(row[0])


def _insert_orderevent(org: Organization, order_id: int, inbound_id: int | None) -> int:
    with connection.cursor() as cur:
        cur.execute(
            "insert into orders_orderevent (organization_id, order_id, type, occurred_at,"
            " inbound_event_id, created_at) values (%s, %s, 'order.created', now(), %s, now())"
            " returning id",
            [org.id, order_id, inbound_id],
        )
        row = cur.fetchone()
        assert row is not None
        return int(row[0])


def _seed(org: Organization) -> tuple[Store, int, int, int]:
    store = make_store(org, "s")
    with tenant_context(org.id):
        order_id = _insert_order(org, store)
        inbound_id = _insert_inbound(org, store)
        event_id = _insert_orderevent(org, order_id, inbound_id)
    return store, order_id, inbound_id, event_id


@pytest.mark.parametrize("table", ["ingestion_inboundevent", "orders_order", "orders_orderevent"])
def test_rls_on_new_tables(table):
    a, b = make_org("A"), make_org("B")
    _seed(b)
    with tenant_context(a.id):
        sql = f"select count(*) from {table} where organization_id = %s"  # noqa: S608
        assert count(sql, b.id) == 0
    assert count(f"select count(*) from {table}") == 0  # noqa: S608
    with tenant_context(b.id):
        assert count(f"select count(*) from {table}") == 1  # noqa: S608


def test_order_cannot_point_at_store_of_other_org():
    a, b = make_org("A"), make_org("B")
    store_b = make_store(b, "b")
    with tenant_context(a.id):
        with pytest.raises(IntegrityError):
            with transaction.atomic():
                _insert_order(a, store_b)


@pytest.mark.parametrize("pointing_at", ["order", "inbound_event"])
def test_orderevent_cannot_point_at_other_org_parent(pointing_at: str) -> None:
    a, b = make_org("A"), make_org("B")
    _, order_b, inbound_b, _ = _seed(b)
    _, order_a, inbound_a, _ = _seed(a)
    order_id, inbound_id = (order_b, inbound_a) if pointing_at == "order" else (order_a, inbound_b)
    with tenant_context(a.id):
        with pytest.raises(IntegrityError):
            with transaction.atomic():
                _insert_orderevent(a, order_id, inbound_id)


def test_orderevent_inbound_event_set_null_on_delete():
    a = make_org("A")
    _, _, inbound_id, event_id = _seed(a)
    with tenant_context(a.id):
        with connection.cursor() as cur:
            cur.execute("delete from ingestion_inboundevent where id = %s", [inbound_id])
            cur.execute(
                "select inbound_event_id, organization_id from orders_orderevent where id = %s",
                [event_id],
            )
            row = cur.fetchone()
    assert row == (None, a.id)
