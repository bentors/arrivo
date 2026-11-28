from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from uuid import UUID

from django.db import connection, transaction

_org_id: ContextVar[UUID | None] = ContextVar("org_id", default=None)


class NoTenantContext(RuntimeError):
    pass


def current_org_id() -> UUID | None:
    return _org_id.get()


def _set_config(value: str) -> None:
    with connection.cursor() as cur:
        cur.execute("select set_config('app.current_org', %s, true)", [value])


def activate(org_id: UUID) -> None:
    _org_id.set(org_id)
    _set_config(str(org_id))


def deactivate() -> None:
    _org_id.set(None)
    # After a DB error in an atomic block the SQL would raise; the rollback
    # reverts SET LOCAL anyway.
    if not connection.needs_rollback:
        _set_config("")


@contextmanager
def tenant_context(org_id: UUID) -> Iterator[None]:
    with transaction.atomic():
        activate(org_id)
        try:
            yield
        finally:
            deactivate()
