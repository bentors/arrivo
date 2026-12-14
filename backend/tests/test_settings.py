import importlib

import pytest
from cryptography.fernet import Fernet
from django.core.exceptions import ImproperlyConfigured


def test_production_requires_secret_key(monkeypatch):
    monkeypatch.setenv("DJANGO_DEBUG", "0")
    monkeypatch.delenv("DJANGO_SECRET_KEY", raising=False)
    import config.settings as s

    with pytest.raises(ImproperlyConfigured):
        importlib.reload(s)
    monkeypatch.setenv("DJANGO_DEBUG", "1")
    importlib.reload(s)  # restore for other tests


def test_missing_fernet_key_in_production_raises(monkeypatch):
    monkeypatch.setenv("DJANGO_DEBUG", "0")
    monkeypatch.setenv("DJANGO_SECRET_KEY", "x")
    monkeypatch.delenv("ARRIVO_FERNET_KEY", raising=False)
    import config.settings as s

    with pytest.raises(ImproperlyConfigured):
        importlib.reload(s)
    monkeypatch.setenv("DJANGO_DEBUG", "1")
    importlib.reload(s)  # restore for other tests


def test_invalid_fernet_key_in_production_raises(monkeypatch):
    monkeypatch.setenv("DJANGO_DEBUG", "0")
    monkeypatch.setenv("DJANGO_SECRET_KEY", "x")
    monkeypatch.setenv("ARRIVO_FERNET_KEY", "not-a-key")
    import config.settings as s

    with pytest.raises(ImproperlyConfigured):
        importlib.reload(s)
    monkeypatch.setenv("DJANGO_DEBUG", "1")
    importlib.reload(s)  # restore for other tests


def test_production_security_settings(monkeypatch):
    monkeypatch.setenv("DJANGO_DEBUG", "0")
    monkeypatch.setenv("DJANGO_SECRET_KEY", "x")
    monkeypatch.setenv("ARRIVO_FERNET_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("DJANGO_NUM_PROXIES", "1")
    monkeypatch.setenv("DJANGO_CSRF_TRUSTED_ORIGINS", "https://a.duckdns.org")
    import config.settings as s

    importlib.reload(s)
    assert s.REST_FRAMEWORK["NUM_PROXIES"] == 1
    assert s.SECURE_PROXY_SSL_HEADER == ("HTTP_X_FORWARDED_PROTO", "https")
    assert s.SECURE_HSTS_SECONDS == 3600
    assert s.CSRF_TRUSTED_ORIGINS == ["https://a.duckdns.org"]
    assert s.DATABASES["default"]["OPTIONS"]["connect_timeout"] == 5  # type: ignore[index]
    assert s.CACHES["default"]["BACKEND"] == "django.core.cache.backends.redis.RedisCache"
    monkeypatch.setenv("DJANGO_DEBUG", "1")
    monkeypatch.delenv("DJANGO_NUM_PROXIES")
    monkeypatch.delenv("DJANGO_CSRF_TRUSTED_ORIGINS")
    importlib.reload(s)  # restore for other tests
