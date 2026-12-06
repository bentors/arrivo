from datetime import datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from django.db.models import (
    BooleanField,
    Case,
    OuterRef,
    Prefetch,
    Q,
    QuerySet,
    Subquery,
    Value,
    When,
)
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import generics
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from config.pagination import StandardPagination
from orders.metrics import store_overview
from orders.models import Order, OrderEvent
from orders.serializers import (
    OrderDetailSerializer,
    OrderFilterSerializer,
    OrderListSerializer,
    OverviewSerializer,
)
from sla.models import StageClock
from stores.models import Store
from tenancy.views import OrgScopedMixin


def with_sla_status(qs: QuerySet[Order]) -> QuerySet[Order]:
    """Annotate `sla_status`: the open clock's status, else the latest clock's, else null."""
    is_open = Case(
        When(Q(finished_at__isnull=True) & ~Q(status="canceled"), then=Value(True)),
        default=Value(False),
        output_field=BooleanField(),
    )
    clock = (
        StageClock.objects.filter(order=OuterRef("pk"))
        .annotate(is_open=is_open)
        # "-stage" breaks started_at ties toward the later stage: "transit" > "handling".
        .order_by("-is_open", "-started_at", "-stage")
        .values("status")[:1]
    )
    return qs.annotate(sla_status=Subquery(clock))


class OrderListView(OrgScopedMixin, generics.ListAPIView[Order]):
    """A store's orders, newest first, with SLA status and filters."""

    serializer_class = OrderListSerializer
    pagination_class = StandardPagination

    @extend_schema(parameters=[OrderFilterSerializer])
    def get(self, request, *args, **kwargs):  # type: ignore[no-untyped-def]
        return super().get(request, *args, **kwargs)

    def get_queryset(self) -> QuerySet[Order]:
        if getattr(self, "swagger_fake_view", False):
            return QuerySet(model=Order).none()  # schema generation has no tenant context
        store = Store.objects.filter(pk=self.kwargs["store_id"]).first()
        if store is None:
            raise NotFound
        f = OrderFilterSerializer(data=self.request.query_params)
        f.is_valid(raise_exception=True)
        q = f.validated_data
        qs = with_sla_status(Order.objects.filter(store=store))
        if "stage" in q:
            qs = qs.filter(current_stage=q["stage"])
        if "sla_status" in q:
            qs = qs.filter(sla_status=q["sla_status"])  # type: ignore[misc]
        tz = ZoneInfo(store.timezone)
        if "placed_from" in q:
            qs = qs.filter(placed_at__gte=datetime.combine(q["placed_from"], time.min, tz))
        if "placed_to" in q:
            try:
                end = datetime.combine(q["placed_to"] + timedelta(days=1), time.min, tz)
            except OverflowError:  # 9999-12-31 has no next day
                raise ValidationError({"placed_to": ["out of range"]}) from None
            qs = qs.filter(placed_at__lt=end)
        return qs.order_by("-placed_at", "-id")


class OrderDetailView(OrgScopedMixin, generics.RetrieveAPIView[Order]):
    """One order with its timeline events and stage clocks."""

    serializer_class = OrderDetailSerializer

    def get_queryset(self) -> QuerySet[Order]:
        if getattr(self, "swagger_fake_view", False):
            return QuerySet(model=Order).none()  # schema generation has no tenant context
        return Order.objects.filter(store_id=self.kwargs["store_id"]).prefetch_related(
            Prefetch("events", OrderEvent.objects.order_by("occurred_at", "id")),
            Prefetch("clocks", StageClock.objects.order_by("started_at")),
        )


class StoreOverviewView(OrgScopedMixin, APIView):
    """Late and at-risk counts, weekly SLA results, stage averages and rejected events."""

    @extend_schema(responses=OverviewSerializer)
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        store = Store.objects.filter(pk=self.kwargs["store_id"]).first()
        if store is None:
            raise NotFound
        return Response(OverviewSerializer(store_overview(store, timezone.now())).data)
