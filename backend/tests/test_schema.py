from pathlib import Path

import yaml
from django.core.management import call_command


def test_schema_documents_health(client):
    r = client.get("/api/schema/?format=json")
    assert r.status_code == 200
    assert "/api/health/" in r.json()["paths"]


def test_committed_schema_is_current(tmp_path):
    out = tmp_path / "openapi.yaml"
    call_command("spectacular", "--file", str(out), "--validate", "--fail-on-warn")
    committed = Path(__file__).resolve().parents[1] / "openapi.yaml"
    assert yaml.safe_load(out.read_text()) == yaml.safe_load(committed.read_text()), (
        "openapi.yaml is stale: run `make schema`"
    )
