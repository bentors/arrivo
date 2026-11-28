from unittest.mock import patch

import pytest
from django.db.utils import OperationalError


@pytest.mark.django_db
def test_health_ok(client):
    r = client.get("/api/health/")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "database": "ok"}


@pytest.mark.django_db
def test_health_reports_database_down(client):
    with patch("config.health.connection.cursor", side_effect=OperationalError):
        r = client.get("/api/health/")
    assert r.status_code == 503
    assert r.json() == {"status": "error", "database": "error"}
