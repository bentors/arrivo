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


def _insert_setting(org: Organization, store: Store) -> None:
    with connection.cursor() as cur:
        cur.execute(
            "insert into alerts_alertsetting (organization_id, store_id, recipients,"
            " notify_at_risk, notify_breached) values (%s, %s, '{a@x.com}', true, true)",
            [org.id, store.id],
        )


def _insert_notification(org: Organization, order_id: int) -> None:
    with connection.cursor() as cur:
        cur.execute(
            "insert into alerts_notification (organization_id, order_id, stage, level,"
            " created_at, emailed_at) values (%s, %s, 'handling', 'at_risk', now(), null)",
            [org.id, order_id],
        )


def test_alertsetting_rls():
    a, b = make_org("A"), make_org("B")
    store = make_store(a, "s")
    with tenant_context(a.id):
        _insert_setting(a, store)
    sql = "select count(*) from alerts_alertsetting"
    with tenant_context(b.id):
        assert count(sql) == 0
    with tenant_context(a.id):
        assert count(sql) == 1


def test_notification_rls():
    a, b = make_org("A"), make_org("B")
    with tenant_context(a.id):
        _insert_notification(a, _insert_order(a, make_store(a, "s")))
    sql = "select count(*) from alerts_notification"
    with tenant_context(b.id):
        assert count(sql) == 0
    with tenant_context(a.id):
        assert count(sql) == 1


def test_notification_org_must_match_order():
    a, b = make_org("A"), make_org("B")
    with tenant_context(a.id):
        order_a = _insert_order(a, make_store(a, "s"))
    with tenant_context(b.id), pytest.raises(IntegrityError), transaction.atomic():
        _insert_notification(b, order_a)


def test_notification_unique():
    a = make_org("A")
    with tenant_context(a.id):
        order = _insert_order(a, make_store(a, "s"))
        _insert_notification(a, order)
        with pytest.raises(IntegrityError), transaction.atomic():
            _insert_notification(a, order)
