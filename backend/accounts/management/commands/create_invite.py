from typing import Any

from django.core.management.base import BaseCommand

from accounts.models import Invite, Role, invite_url


class Command(BaseCommand):
    help = "Create an owner invite that starts a new organization and print its link."

    def handle(self, *args: Any, **options: Any) -> None:
        _, token = Invite.issue(organization=None, role=Role.OWNER, created_by=None)
        self.stdout.write(invite_url(token))
