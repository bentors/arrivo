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


def test_sentry_only_with_dsn(monkeypatch):
    import sentry_sdk

    import config.settings as s

    calls = []
    monkeypatch.setattr(sentry_sdk, "init", lambda **kw: calls.append(kw))
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    importlib.reload(s)
    assert calls == []

    monkeypatch.setenv("SENTRY_DSN", "https://k@o0.ingest.sentry.io/0")
    importlib.reload(s)
    assert len(calls) == 1
    dc = calls[0]["data_collection"]
    assert dc["user_info"] is False
    assert dc["stack_frame_variables"] is False
    assert dc["cookies"] == {"mode": "off"}
    assert dc["http_bodies"] == []
    assert "send_default_pii" not in calls[0]
    assert calls[0]["traces_sample_rate"] == 0.05
    monkeypatch.delenv("SENTRY_DSN")
    importlib.reload(s)  # restore for other tests


@pytest.mark.parametrize("proxies", [None, "", "0"])
def test_production_requires_num_proxies(monkeypatch, proxies):
    monkeypatch.setenv("DJANGO_DEBUG", "0")
    monkeypatch.setenv("DJANGO_SECRET_KEY", "x")
    monkeypatch.setenv("ARRIVO_FERNET_KEY", Fernet.generate_key().decode())
    if proxies is None:
        monkeypatch.delenv("DJANGO_NUM_PROXIES", raising=False)
    else:
        monkeypatch.setenv("DJANGO_NUM_PROXIES", proxies)
    import config.settings as s

    try:
        with pytest.raises(ImproperlyConfigured, match="NUM_PROXIES"):
            importlib.reload(s)
    finally:
        monkeypatch.setenv("DJANGO_DEBUG", "1")
        importlib.reload(s)  # restore for other tests


def test_empty_num_proxies_is_tolerated_in_debug(monkeypatch):
    monkeypatch.setenv("DJANGO_DEBUG", "1")
    monkeypatch.setenv("DJANGO_NUM_PROXIES", "")
    import config.settings as s

    try:
        importlib.reload(s)
        assert s.REST_FRAMEWORK["NUM_PROXIES"] is None
    finally:
        monkeypatch.delenv("DJANGO_NUM_PROXIES")
        importlib.reload(s)
