from typing import Any, ClassVar, cast
from uuid import UUID

from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import SAFE_METHODS
from rest_framework.request import Request
from rest_framework.response import Response

from accounts.models import Membership, User
from tenancy.context import activate, deactivate


class OrgScopedMixin:
    """Activates the tenant context for `org_id` inside the request transaction.

    Put before the DRF view class. Non-members get 404 (never 403) so ids cannot be probed.
    """

    write_roles: ClassVar[set[str]] = {"owner", "member"}

    @property
    def org_id(self) -> UUID:
        org_id: UUID = self.kwargs["org_id"]  # type: ignore[attr-defined]
        return org_id

    def initial(self, request: Request, *args: Any, **kwargs: Any) -> None:
        super().initial(request, *args, **kwargs)  # type: ignore[misc]
        membership = Membership.objects.filter(
            user=cast(User, request.user), organization_id=self.org_id
        ).first()
        if membership is None:
            raise NotFound
        if request.method not in SAFE_METHODS and membership.role not in self.write_roles:
            raise PermissionDenied
        request.membership = membership  # type: ignore[attr-defined]
        activate(self.org_id)

    def finalize_response(
        self, request: Request, response: Response, *args: Any, **kwargs: Any
    ) -> Response:
        deactivate()
        return super().finalize_response(request, response, *args, **kwargs)  # type: ignore[misc,no-any-return]
