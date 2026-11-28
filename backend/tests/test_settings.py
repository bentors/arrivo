import importlib

import pytest
from django.core.exceptions import ImproperlyConfigured


def test_production_requires_secret_key(monkeypatch):
    monkeypatch.setenv("DJANGO_DEBUG", "0")
    monkeypatch.delenv("DJANGO_SECRET_KEY", raising=False)
    import config.settings as s

    with pytest.raises(ImproperlyConfigured):
        importlib.reload(s)
    monkeypatch.setenv("DJANGO_DEBUG", "1")
    importlib.reload(s)  # restore for other tests
