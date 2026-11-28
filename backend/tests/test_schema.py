from pathlib import Path

import pytest
import yaml
from django.core.management import call_command
from django.test import RequestFactory
from drf_spectacular.views import SpectacularSwaggerView


@pytest.mark.django_db  # ATOMIC_REQUESTS opens a transaction for every view
def test_schema_documents_health(client):
    r = client.get("/api/schema/?format=json")
    assert r.status_code == 200
    assert "/api/health/" in r.json()["paths"]


def test_committed_schema_is_current(tmp_path):
    out = tmp_path / "openapi.yaml"
    call_command("spectacular", "--file", str(out), "--lang", "en", "--validate", "--fail-on-warn")
    committed = Path(__file__).resolve().parents[1] / "openapi.yaml"
    assert yaml.safe_load(out.read_text()) == yaml.safe_load(committed.read_text()), (
        "openapi.yaml is stale: run `make schema`"
    )


def test_swagger_ui_renders():
    # Calls the view directly: urls.py only mounts it when DEBUG is set at import time.
    request = RequestFactory().get("/api/docs/")
    response = SpectacularSwaggerView.as_view(url_name="schema")(request)
    response.render()
    assert response.status_code == 200
