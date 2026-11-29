import secrets
from typing import Any

from django.db.models import QuerySet
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import BaseSerializer

from sla.services import recompute_open_deadlines
from stores.crypto import encrypt
from stores.models import ApiKey, Store
from stores.serializers import (
    ApiKeyCreatedSerializer,
    ApiKeyCreateSerializer,
    ApiKeySerializer,
    StoreSerializer,
)
from tenancy.views import OrgScopedMixin


class KeyLimitReached(APIException):
    status_code = 409


class StoreViewSet(
    OrgScopedMixin,
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet[Store],
):
    """List, create, retrieve and update the stores of an organization."""

    serializer_class = StoreSerializer
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self) -> QuerySet[Store]:
        if getattr(self, "swagger_fake_view", False):
            return QuerySet(model=Store).none()  # schema generation has no tenant context
        return Store.objects.order_by("created_at")

    def perform_create(self, serializer: BaseSerializer[Store]) -> None:
        serializer.save(organization_id=self.org_id)

    def perform_update(self, serializer: BaseSerializer[Store]) -> None:
        old_tz = serializer.instance.timezone if serializer.instance else None
        store = serializer.save()
        if store.timezone != old_tz:
            recompute_open_deadlines(store, timezone.now())  # days are counted in store tz


class ApiKeyViewSet(OrgScopedMixin, viewsets.GenericViewSet[ApiKey]):
    """List, create and revoke the API keys of a store. The secret is returned only on create."""

    serializer_class = ApiKeySerializer

    def _store(self, *, lock: bool = False) -> Store:
        qs = Store.objects.select_for_update() if lock else Store.objects.all()
        store: Store | None = qs.filter(pk=self.kwargs["store_id"]).first()
        if store is None:
            raise NotFound
        return store

    def get_queryset(self) -> QuerySet[ApiKey]:
        if getattr(self, "swagger_fake_view", False):
            return QuerySet(model=ApiKey).none()  # schema generation has no tenant context
        return ApiKey.objects.filter(store=self._store()).order_by("created_at")

    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return Response(self.get_serializer(self.get_queryset(), many=True).data)

    @extend_schema(request=ApiKeyCreateSerializer, responses={201: ApiKeyCreatedSerializer})
    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        data = ApiKeyCreateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        store = self._store(lock=True)  # serializes concurrent creates for this store
        active = ApiKey.objects.filter(store=store, revoked_at__isnull=True).count()
        if active >= ApiKey.MAX_ACTIVE:
            raise KeyLimitReached(f"A store can have at most {ApiKey.MAX_ACTIVE} active API keys.")
        secret = "sk_" + secrets.token_urlsafe(32)
        key = ApiKey.objects.create(
            organization_id=self.org_id,
            store=store,
            secret_encrypted=encrypt(secret),
            **data.validated_data,
        )
        key.secret = secret
        return Response(
            ApiKeyCreatedSerializer(key).data,
            status=status.HTTP_201_CREATED,
            headers={"Cache-Control": "no-store"},
        )

    @extend_schema(request=None, responses=ApiKeySerializer)
    @action(detail=True, methods=["post"])
    def revoke(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        key = self.get_queryset().select_for_update().filter(pk=kwargs["pk"]).first()
        if key is None:
            raise NotFound
        if key.revoked_at is None:
            key.revoked_at = timezone.now()
            key.save(update_fields=["revoked_at"])
        return Response(ApiKeySerializer(key).data)
