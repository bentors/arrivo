import hashlib
from datetime import timedelta
from io import StringIO

import pytest
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts.models import Invite, Membership, Organization, Role, User

pytestmark = pytest.mark.django_db


def test_issue_stores_only_hash():
    invite, token = Invite.issue(organization=None, role=Role.OWNER, created_by=None)
    row = Invite.objects.get()
    assert row.pk == invite.pk
    assert bytes(row.token_hash) == hashlib.sha256(token.encode()).digest()
    assert token.encode() != bytes(row.token_hash)


def test_issue_expires_in_7_days():
    invite, _ = Invite.issue(organization=None, role=Role.OWNER, created_by=None)
    assert abs(invite.expires_at - (timezone.now() + timedelta(days=7))) < timedelta(seconds=5)


def test_is_expired_after_expiry():
    invite, _ = Invite.issue(organization=None, role=Role.OWNER, created_by=None)
    assert not invite.is_expired
    invite.expires_at = timezone.now() - timedelta(seconds=1)
    assert invite.is_expired


def test_membership_unique_per_user_and_org():
    user = User.objects.create_user("a@x.com", "x")
    org = Organization.objects.create(name="Loja")
    Membership.objects.create(user=user, organization=org, role=Role.OWNER)
    with pytest.raises(IntegrityError), transaction.atomic():
        Membership.objects.create(user=user, organization=org, role=Role.MEMBER)


def test_create_invite_command_prints_url():
    out = StringIO()
    call_command("create_invite", stdout=out)
    assert out.getvalue().startswith("http://localhost:5173/invite/")
    invite = Invite.objects.get()
    assert invite.organization is None
    assert invite.role == "owner"
