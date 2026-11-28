from django.db.models import QuerySet
from rest_framework import mixins, viewsets
from rest_framework.serializers import BaseSerializer

from stores.models import Store
from stores.serializers import StoreSerializer
from tenancy.views import OrgScopedMixin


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
