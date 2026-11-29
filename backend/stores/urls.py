from django.urls import path
from rest_framework.routers import SimpleRouter

from ingestion.views import RejectedEventListView
from stores.views import ApiKeyViewSet, StoreViewSet

router = SimpleRouter()
router.register("stores", StoreViewSet, basename="store")
urlpatterns = [
    path(
        "stores/<uuid:store_id>/api-keys/",
        ApiKeyViewSet.as_view({"get": "list", "post": "create"}),
        name="apikey-list",
    ),
    path(
        "stores/<uuid:store_id>/api-keys/<uuid:pk>/revoke/",
        ApiKeyViewSet.as_view({"post": "revoke"}),
        name="apikey-revoke",
    ),
    path(
        "stores/<uuid:store_id>/rejected-events/",
        RejectedEventListView.as_view(),
        name="rejected-event-list",
    ),
    *router.urls,
]
