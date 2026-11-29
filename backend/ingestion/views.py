from typing import Any, cast

from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import NotFound, ParseError, UnsupportedMediaType
from rest_framework.parsers import JSONParser
from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from ingestion.auth import EventThrottle, SignatureAuthentication
from ingestion.models import InboundEvent, Source
from ingestion.models import Status as EventStatus
from ingestion.serializers import (
    EventSerializer,
    ReceiptSerializer,
    RejectedEventSerializer,
    error_codes,
)
from ingestion.tasks import process_inbound_event
from stores.models import ApiKey, Store
from tenancy.context import tenant_context
from tenancy.views import OrgScopedMixin

MAX_EVENT_ID = 100
PROCESSING_FAILED = "processing: failed"  # error the 24h sweeper sets (ingestion.tasks)


def _is_utf8(value: str) -> bool:
    # a lone surrogate (JSON "\ud800") cannot be stored: psycopg would raise
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


class HasSignedKey(BasePermission):
    def has_permission(self, request: Request, view: Any) -> bool:
        return request.auth is not None


class EventReceiveView(APIView):
    authentication_classes = [SignatureAuthentication]
    permission_classes = [HasSignedKey]
    throttle_classes = [EventThrottle]
    parser_classes = [JSONParser]

    @extend_schema(
        request=EventSerializer,
        responses={200: ReceiptSerializer, 202: ReceiptSerializer, 400: ReceiptSerializer},
        auth=[],
    )
    def post(self, request: Request) -> Response:
        try:
            data = request.data
        except (ParseError, UnsupportedMediaType):
            data = None
        event_id = data.get("event_id") if isinstance(data, dict) else None
        if isinstance(event_id, str):
            event_id = event_id.strip()
        if (
            not isinstance(event_id, str)
            or "\x00" in event_id
            or not 0 < len(event_id) <= MAX_EVENT_ID
            or not _is_utf8(event_id)
        ):
            return Response({"event_id": ["invalid"]}, status=status.HTTP_400_BAD_REQUEST)

        # organization and store come only from the key, never from the body.
        key = cast(ApiKey, request.auth)
        serializer = EventSerializer(data=data)
        valid = serializer.is_valid()
        defaults: dict[str, Any]
        if valid:
            defaults = {
                "event_type": serializer.validated_data["type"],
                "occurred_at": serializer.validated_data["occurred_at"],
                "payload": dict(serializer.data),
            }
        else:
            defaults = {
                "status": EventStatus.REJECTED,
                "error": error_codes(serializer.errors),
            }
            # a field that validated on its own is safe to keep (a choice value or a datetime)
            for name, column in (("type", "event_type"), ("occurred_at", "occurred_at")):
                if name not in serializer.errors:
                    defaults[column] = serializer.fields[name].run_validation(
                        cast(dict[str, Any], data)[name]
                    )

        with tenant_context(key.organization_id):
            event, created = InboundEvent.objects.get_or_create(
                organization_id=key.organization_id,
                store_id=key.store_id,
                source=Source.API,
                external_event_id=event_id,
                defaults=defaults,
            )
            revived = False
            if not created and valid:
                # the 24h sweeper rejects valid events when workers are down: a resend revives them
                revived = bool(
                    InboundEvent.objects.filter(
                        pk=event.pk, status=EventStatus.REJECTED, error=PROCESSING_FAILED
                    ).update(
                        **defaults,
                        status=EventStatus.PENDING,
                        error=None,
                        processed_at=None,
                        received_at=timezone.now(),
                    )
                )
                if revived:
                    event.refresh_from_db()
            if (created or revived) and valid:
                org_id, pk = str(key.organization_id), event.id
                # robust: a broker error after commit must not 500 a stored event (sweeper requeues)
                transaction.on_commit(lambda: process_inbound_event.delay(org_id, pk), robust=True)

        code: int
        if not created and not revived:
            code = status.HTTP_200_OK
        else:
            code = status.HTTP_202_ACCEPTED if valid else status.HTTP_400_BAD_REQUEST
        return Response(ReceiptSerializer(event).data, status=code)


class RejectedEventListView(OrgScopedMixin, generics.ListAPIView[InboundEvent]):
    """The latest rejected events of a store, newest first."""

    serializer_class = RejectedEventSerializer
    pagination_class = None

    def get_queryset(self) -> QuerySet[InboundEvent]:
        if getattr(self, "swagger_fake_view", False):
            return QuerySet(model=InboundEvent).none()  # schema generation has no tenant context
        if not Store.objects.filter(pk=self.kwargs["store_id"]).exists():
            raise NotFound
        # ponytail: fixed cap, paginate when the orders list brings pagination in phase 4
        return InboundEvent.objects.filter(
            store_id=self.kwargs["store_id"], status=EventStatus.REJECTED
        ).order_by("-received_at", "-id")[:100]
