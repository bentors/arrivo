from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from uuid import UUID

from django.db import DatabaseError, connection, transaction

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


def _restore(org_id: UUID | None) -> None:
    _org_id.set(org_id)
    try:
        _set_config("" if org_id is None else str(org_id))
    except DatabaseError:
        pass  # the transaction rollback reverts SET LOCAL anyway


def deactivate() -> None:
    _restore(None)


@contextmanager
def tenant_context(org_id: UUID) -> Iterator[None]:
    prev = current_org_id()
    with transaction.atomic():
        activate(org_id)
        try:
            yield
        finally:
            _restore(prev)
