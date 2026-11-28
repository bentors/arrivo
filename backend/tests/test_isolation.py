from uuid import UUID

import pytest
from django.db import connection, transaction
from django.db.utils import ProgrammingError

from stores.models import Store
from tenancy.context import NoTenantContext, current_org_id, tenant_context

from .factories import make_org, make_store

pytestmark = pytest.mark.django_db


def count(sql: str, *params: UUID) -> int:
    with connection.cursor() as cur:
        cur.execute(sql, list(params))
        row = cur.fetchone()
    assert row is not None
    return int(row[0])


@pytest.fixture
def orgs():
    a, b = make_org("A"), make_org("B")
    make_store(a, "a-store")
    make_store(b, "b-store")
    return a, b


def test_rls_hides_other_org_even_bypassing_manager(orgs):
    a, b = orgs
    with tenant_context(a.id):
        assert count("select count(*) from stores_store where organization_id = %s", b.id) == 0
        assert Store._base_manager.count() == 1


def test_no_context_raw_query_returns_nothing(orgs):
    assert count("select count(*) from stores_store") == 0


def test_no_context_manager_raises(orgs):
    with pytest.raises(NoTenantContext):
        Store.objects.all()


def test_context_cleared_after_block(orgs):
    a, _ = orgs
    with tenant_context(a.id):
        pass
    assert count("select count(*) from stores_store") == 0
    assert current_org_id() is None


def test_with_check_blocks_cross_org_insert(orgs):
    a, b = orgs
    with tenant_context(a.id):
        with pytest.raises(ProgrammingError, match="row-level security"):
            with transaction.atomic():
                Store(organization=b, name="x").save()


def test_tenant_manager_filters_to_current_org(orgs):
    a, _ = orgs
    with tenant_context(a.id):
        assert Store.objects.count() == 1


def test_nested_context_restores_outer(orgs):
    a, b = orgs
    with tenant_context(a.id):
        with tenant_context(b.id):
            assert current_org_id() == b.id
        assert current_org_id() == a.id
        assert count("select count(*) from stores_store where organization_id = %s", a.id) == 1
