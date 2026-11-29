from django.conf import settings
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from accounts import views
from config.health import HealthView

urlpatterns = [
    path("api/health/", HealthView.as_view()),
    path("api/auth/", include("accounts.urls")),
    path("api/invites/lookup/", views.InviteLookupView.as_view()),
    path("api/invites/accept/", views.InviteAcceptView.as_view()),
    path("api/orgs/<uuid:org_id>/invites/", include("accounts.org_urls")),
    path("api/orgs/<uuid:org_id>/", include("stores.urls")),
    path("api/v1/", include("ingestion.urls")),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
]

if settings.DEBUG:
    urlpatterns.append(path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema")))
