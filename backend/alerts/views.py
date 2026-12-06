from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response

from alerts.models import AlertSetting
from alerts.serializers import AlertSettingSerializer
from sla.views import _StoreScopedView


class AlertSettingView(_StoreScopedView):
    """Read and replace who gets the hourly alert email for a store."""

    @extend_schema(responses=AlertSettingSerializer)
    def get(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        row = AlertSetting.objects.filter(store=self._store()).first()
        return Response(
            {
                "recipients": row.recipients if row else [],
                "notify_at_risk": row.notify_at_risk if row else True,
                "notify_breached": row.notify_breached if row else True,
            }
        )

    @extend_schema(request=AlertSettingSerializer, responses=AlertSettingSerializer)
    def put(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        data = AlertSettingSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        store = self._store()
        AlertSetting.objects.update_or_create(
            store=store,
            defaults={**data.validated_data, "organization_id": self.org_id},
        )
        return Response(data.validated_data)
