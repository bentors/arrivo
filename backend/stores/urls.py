from django.urls import path
from rest_framework.routers import SimpleRouter

from alerts.views import AlertSettingView
from ingestion.views import RejectedEventListView
from orders.views import OrderDetailView, OrderListView, StoreOverviewView
from sla.views import DayOffDetailView, DayOffListView, SlaPolicyView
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
    path("stores/<uuid:store_id>/overview/", StoreOverviewView.as_view(), name="store-overview"),
    path("stores/<uuid:store_id>/orders/", OrderListView.as_view(), name="order-list"),
    path(
        "stores/<uuid:store_id>/orders/<int:pk>/",
        OrderDetailView.as_view(),
        name="order-detail",
    ),
    path(
        "stores/<uuid:store_id>/sla-policy/",
        SlaPolicyView.as_view(),
        name="sla-policy",
    ),
    path("stores/<uuid:store_id>/days-off/", DayOffListView.as_view(), name="day-off-list"),
    path(
        "stores/<uuid:store_id>/days-off/<int:pk>/",
        DayOffDetailView.as_view(),
        name="day-off-detail",
    ),
    path(
        "stores/<uuid:store_id>/alert-settings/",
        AlertSettingView.as_view(),
        name="alert-settings",
    ),
    *router.urls,
]
