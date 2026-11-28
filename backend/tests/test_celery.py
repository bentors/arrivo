from django.conf import settings


def test_celery_app_uses_django_settings():
    from config import celery_app

    assert celery_app.main == "arrivo"
    assert celery_app.conf.broker_url == settings.CELERY_BROKER_URL
    assert celery_app.conf.timezone == "America/Sao_Paulo"
