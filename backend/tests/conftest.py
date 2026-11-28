import pytest
from django.conf import settings
from django.core.cache import cache
from django.db import connections


@pytest.fixture(scope="session")
def django_db_modify_db_settings(django_db_modify_db_settings_parallel_suffix):
    settings.DATABASES["default"].update(settings.DB_CREDENTIALS["owner"])


@pytest.fixture(scope="session")
def django_db_setup(django_db_setup, django_db_blocker):
    def use(role: str) -> None:
        conn = connections["default"]
        conn.close()
        conn.settings_dict.update(settings.DB_CREDENTIALS[role])

    with django_db_blocker.unblock():
        use("app")
    yield
    with django_db_blocker.unblock():
        use("owner")  # the owner drops the test database


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()  # throttle counters (Task 4)
