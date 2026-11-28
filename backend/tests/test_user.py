import pytest
from django.db import IntegrityError, transaction

from accounts.models import User

pytestmark = pytest.mark.django_db


def test_create_user_lowercases_email():
    user = User.objects.create_user("Ana@Loja.COM", "x")
    assert user.email == "ana@loja.com"
    assert user.check_password("x")


def test_create_superuser():
    assert User.objects.create_superuser("root@loja.com", "x").is_superuser


def test_email_is_unique_case_insensitively():
    User.objects.create_user("ana@loja.com")
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create_user("ANA@loja.com")
