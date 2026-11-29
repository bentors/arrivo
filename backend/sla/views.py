from typing import Any

from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from sla.models import SlaPolicy, SlaStage, StoreDayOff
from sla.serializers import SlaPolicySerializer, StoreDayOffSerializer
from sla.services import get_targets, recompute_open_deadlines
from stores.models import Store
from tenancy.views import OrgScopedMixin


class _StoreScopedView(OrgScopedMixin, APIView):
    def _store(self, *, lock: bool = False) -> Store:
        qs = Store.objects.select_for_update() if lock else Store.objects.all()
        store: Store | None = qs.filter(pk=self.kwargs["store_id"]).first()
        if store is None:
            raise NotFound
        return store


class SlaPolicyView(_StoreScopedView):
    """Read and replace the SLA targets (business days per stage) of a store."""

    @staticmethod
    def _body(store: Store) -> dict[str, int]:
        targets = get_targets(store.id)
        return {s.value: targets[s] for s in SlaStage}

    @extend_schema(responses=SlaPolicySerializer)
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return Response(self._body(self._store()))

    @extend_schema(request=SlaPolicySerializer, responses=SlaPolicySerializer)
    def put(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        data = SlaPolicySerializer(data=request.data)
        data.is_valid(raise_exception=True)
        store = self._store()
        for stage, days in data.validated_data.items():
            SlaPolicy.objects.update_or_create(
                store=store,
                stage=stage,
                defaults={"organization_id": self.org_id, "target_business_days": days},
            )
        return Response(self._body(store))


class DayOffListView(_StoreScopedView):
    """List and add the days a store is closed; open deadlines move accordingly."""

    @extend_schema(responses=StoreDayOffSerializer(many=True))
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        days = StoreDayOff.objects.filter(store=self._store()).order_by("day")
        return Response(StoreDayOffSerializer(days, many=True).data)

    @extend_schema(request=StoreDayOffSerializer, responses={201: StoreDayOffSerializer})
    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        # lock the store first: serializes day-off writes so each recompute sees the other's
        # change (order store -> clocks; ingestion takes order -> clocks, so no cycle)
        store = self._store(lock=True)
        data = StoreDayOffSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        if StoreDayOff.objects.filter(store=store, day=data.validated_data["day"]).exists():
            raise ValidationError({"day": ["duplicate"]})
        day = data.save(organization_id=self.org_id, store=store)
        # ponytail: recompute_open_deadlines runs in the request and locks the store and all its
        # open clocks; fine for small stores, move it to a Celery task after commit if a store
        # has ~10k+ open clocks
        recompute_open_deadlines(store, timezone.now())
        return Response(StoreDayOffSerializer(day).data, status=status.HTTP_201_CREATED)


class DayOffDetailView(_StoreScopedView):
    @extend_schema(responses={204: None})
    def delete(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        # lock the store first: serializes day-off writes so each recompute sees the other's
        # change (order store -> clocks; ingestion takes order -> clocks, so no cycle)
        store = self._store(lock=True)
        deleted, _ = StoreDayOff.objects.filter(store=store, pk=kwargs["pk"]).delete()
        if not deleted:
            raise NotFound
        recompute_open_deadlines(store, timezone.now())
        return Response(status=status.HTTP_204_NO_CONTENT)
