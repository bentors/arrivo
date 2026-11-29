from django.urls import path

from ingestion.views import EventReceiveView

urlpatterns = [path("events", EventReceiveView.as_view())]
