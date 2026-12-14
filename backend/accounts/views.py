from typing import cast
from uuid import UUID

from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables
from drf_spectacular.utils import OpenApiResponse, extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.exceptions import APIException, NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from accounts.demo import DEMO_EMAIL, VIEWER_EMAIL
from accounts.models import Invite, Membership, Organization, Role, User, invite_url
from accounts.serializers import (
    InviteAcceptSerializer,
    InviteCreatedSerializer,
    InviteCreateSerializer,
    InviteLookupResponseSerializer,
    InviteTokenSerializer,
    LoginSerializer,
    MeSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetSerializer,
)
from accounts.tasks import send_password_reset_email
from tenancy.views import OrgScopedMixin

Detail = inline_serializer("Detail", {"detail": serializers.CharField()})
NO_CONTENT = OpenApiResponse(description="No content")


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CsrfView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(responses={204: NO_CONTENT})
    def get(self, request: Request) -> Response:
        return Response(status=204)


@method_decorator(csrf_protect, name="dispatch")
@method_decorator(sensitive_post_parameters("password"), name="dispatch")
class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    @extend_schema(request=LoginSerializer, responses={200: MeSerializer, 400: Detail})
    @sensitive_variables()
    def post(self, request: Request) -> Response:
        data = LoginSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        user = authenticate(
            request,
            username=data.validated_data["email"].lower(),
            password=data.validated_data["password"],
        )
        if user is None:
            return Response({"detail": "Invalid email or password."}, status=400)
        login(request, user)
        return Response(MeSerializer(user).data)


@method_decorator(csrf_protect, name="dispatch")
class LogoutView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(request=None, responses={204: NO_CONTENT})
    def post(self, request: Request) -> Response:
        logout(request._request)
        return Response(status=204)


class MeView(APIView):
    @extend_schema(responses=MeSerializer)
    def get(self, request: Request) -> Response:
        return Response(MeSerializer(cast(User, request.user)).data)


@method_decorator(csrf_protect, name="dispatch")
class PasswordResetView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset"

    @extend_schema(request=PasswordResetSerializer, responses={204: NO_CONTENT})
    def post(self, request: Request) -> Response:
        data = PasswordResetSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        email = data.validated_data["email"].lower()
        user = User.objects.filter(email=email, is_active=True).first()
        if user is not None and email not in (DEMO_EMAIL, VIEWER_EMAIL):
            transaction.on_commit(
                lambda: send_password_reset_email.delay(str(user.pk)), robust=True
            )
        return Response(status=204)


@method_decorator(csrf_protect, name="dispatch")
@method_decorator(sensitive_post_parameters("new_password", "token"), name="dispatch")
class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(request=PasswordResetConfirmSerializer, responses={204: NO_CONTENT, 400: Detail})
    @sensitive_variables()
    def post(self, request: Request) -> Response:
        data = PasswordResetConfirmSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        invalid = Response({"detail": "Invalid or expired reset link."}, status=400)
        try:
            user = User.objects.get(pk=force_str(urlsafe_base64_decode(data.validated_data["uid"])))
        except (
            User.DoesNotExist,
            DjangoValidationError,
            ValueError,
            TypeError,
            OverflowError,
            UnicodeDecodeError,
        ):
            return invalid
        if not user.is_active or not default_token_generator.check_token(
            user, data.validated_data["token"]
        ):
            return invalid
        try:
            validate_password(data.validated_data["new_password"], user)
        except DjangoValidationError as e:
            return Response({"detail": " ".join(e.messages)}, status=400)
        user.set_password(data.validated_data["new_password"])
        user.save(update_fields=["password"])
        return Response(status=204)


class Gone(APIException):
    status_code = 410


class Conflict(APIException):
    status_code = 409


def _usable_invite(token: str, *, lock: bool) -> Invite:
    # Caller runs inside ATOMIC_REQUESTS; the row lock serializes concurrent accepts.
    qs = Invite.objects.select_for_update() if lock else Invite.objects.all()
    invite = qs.filter(token_hash=Invite.hash_token(token)).first()
    if invite is None:
        raise NotFound
    if invite.is_used:
        raise Gone("Invite already used.")
    if invite.is_expired:
        raise Gone("Invite expired.")
    return invite


@method_decorator(csrf_protect, name="dispatch")
@method_decorator(sensitive_post_parameters("token"), name="dispatch")
class InviteLookupView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "invite"

    @extend_schema(
        request=InviteTokenSerializer,
        responses={200: InviteLookupResponseSerializer, 404: Detail, 410: Detail},
    )
    @sensitive_variables()
    def post(self, request: Request) -> Response:
        data = InviteTokenSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        invite = _usable_invite(data.validated_data["token"], lock=False)
        org = invite.organization
        return Response({"organization_name": org.name if org else None, "role": invite.role})


@method_decorator(csrf_protect, name="dispatch")
@method_decorator(sensitive_post_parameters("password", "token"), name="dispatch")
class InviteAcceptView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "invite"

    @extend_schema(
        request=InviteAcceptSerializer,
        responses={
            200: MeSerializer,
            400: Detail,
            403: Detail,
            404: Detail,
            409: Detail,
            410: Detail,
        },
    )
    @sensitive_variables()
    def post(self, request: Request) -> Response:
        data = InviteAcceptSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        v = data.validated_data
        invite = _usable_invite(v["token"], lock=True)
        org = invite.organization
        if request.user.is_authenticated and request.user.email in (DEMO_EMAIL, VIEWER_EMAIL):
            raise PermissionDenied("Demo accounts cannot accept invites.")
        if org is None and not v.get("organization_name"):
            raise ValidationError({"detail": "organization_name is required."})

        if request.user.is_authenticated:
            user = request.user
        else:
            if not v.get("email") or not v.get("password"):
                raise ValidationError({"detail": "email and password are required."})
            email = v["email"].lower()
            if User.objects.filter(email=email).exists():
                raise ValidationError({"detail": "Email already registered. Log in first."})
            try:
                validate_password(v["password"], user=User(email=email))
            except DjangoValidationError as e:
                raise ValidationError({"detail": " ".join(e.messages)}) from e
            try:
                with transaction.atomic():
                    user = User.objects.create_user(email=email, password=v["password"])
            except IntegrityError as e:
                raise ValidationError({"detail": "Email already registered. Log in first."}) from e

        if org is None:
            org = Organization.objects.create(name=v["organization_name"])
            role = Role.OWNER
        else:
            role = Role(invite.role)
            if Membership.objects.filter(user=user, organization=org).exists():
                raise Conflict("Already a member of this organization.")
        Membership.objects.create(user=user, organization=org, role=role)

        invite.used_at = timezone.now()
        invite.used_by = user
        invite.save(update_fields=["used_at", "used_by"])
        login(request, user)
        return Response(MeSerializer(user).data)


class OrgInviteView(OrgScopedMixin, APIView):
    write_roles = {"owner"}

    @extend_schema(
        request=InviteCreateSerializer,
        responses={201: InviteCreatedSerializer, 400: Detail, 403: Detail, 404: Detail},
    )
    def post(self, request: Request, org_id: UUID) -> Response:
        data = InviteCreateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        invite, token = Invite.issue(
            organization=Organization.objects.get(pk=self.org_id),
            role=data.validated_data["role"],
            created_by=cast(User, request.user),
        )
        return Response({"url": invite_url(token), "expires_at": invite.expires_at}, status=201)
