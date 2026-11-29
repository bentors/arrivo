from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from sla.models import SlaPolicy, SlaStage
from sla.serializers import SlaPolicySerializer
from sla.services import get_targets
from stores.models import Store
from tenancy.views import OrgScopedMixin


class SlaPolicyView(OrgScopedMixin, APIView):
    """Read and replace the SLA targets (business days per stage) of a store."""

    def _store(self) -> Store:
        store: Store | None = Store.objects.filter(pk=self.kwargs["store_id"]).first()
        if store is None:
            raise NotFound
        return store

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
