from typing import Any

import pytest
from django.conf import settings
from django.db import connection

pytestmark = pytest.mark.django_db


def _one(sql: str) -> Any:
    with connection.cursor() as cur:
        cur.execute(sql)
        return cur.fetchone()


def test_tests_run_as_app_role():
    assert _one("select current_user") == (settings.DB_CREDENTIALS["app"]["USER"],)


def test_app_role_cannot_bypass_rls():
    row = _one("select rolsuper, rolbypassrls from pg_roles where rolname = current_user")
    assert row == (False, False)


def test_tables_owned_by_owner_role():
    row = _one("select tableowner from pg_tables where tablename = 'accounts_user'")
    assert row == (settings.DB_CREDENTIALS["owner"]["USER"],)
