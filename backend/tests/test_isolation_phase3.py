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


def _insert_policy(org: Organization, store: Store, target: int = 2) -> None:
    with connection.cursor() as cur:
        cur.execute(
            "insert into sla_slapolicy (organization_id, store_id, stage, target_business_days,"
            " updated_at) values (%s, %s, 'handling', %s, now())",
            [org.id, store.id, target],
        )


def _insert_day_off(org: Organization, store: Store) -> None:
    with connection.cursor() as cur:
        cur.execute(
            "insert into sla_storedayoff (organization_id, store_id, day, reason)"
            " values (%s, %s, '2026-12-24', '')",
            [org.id, store.id],
        )


def _insert_clock(org: Organization, order_id: int) -> None:
    with connection.cursor() as cur:
        cur.execute(
            "insert into sla_stageclock (organization_id, order_id, stage, target_business_days,"
            " started_at, due_at, finished_at, status)"
            " values (%s, %s, 'handling', 2, now(), now(), null, 'on_track')",
            [org.id, order_id],
        )


@pytest.mark.parametrize("table", ["sla_slapolicy", "sla_storedayoff", "sla_stageclock"])
def test_rls_on_sla_tables(table):
    a, b = make_org("A"), make_org("B")
    store = make_store(b, "s")
    with tenant_context(b.id):
        _insert_policy(b, store)
        _insert_day_off(b, store)
        _insert_clock(b, _insert_order(b, store))
    with tenant_context(a.id):
        sql = f"select count(*) from {table} where organization_id = %s"  # noqa: S608
        assert count(sql, b.id) == 0
    assert count(f"select count(*) from {table}") == 0  # noqa: S608


def test_clock_cannot_point_at_order_of_other_org():
    a, b = make_org("A"), make_org("B")
    with tenant_context(b.id):
        order_b = _insert_order(b, make_store(b, "s"))
    with tenant_context(a.id), pytest.raises(IntegrityError), transaction.atomic():
        _insert_clock(a, order_b)


def test_policy_target_must_be_positive():
    a = make_org("A")
    store = make_store(a, "s")
    with tenant_context(a.id), pytest.raises(IntegrityError), transaction.atomic():
        _insert_policy(a, store, target=0)
