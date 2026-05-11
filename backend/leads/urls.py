from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import ActivityLogViewSet, CSVUploadView, LeadViewSet

router = DefaultRouter()
router.register("leads", LeadViewSet, basename="lead")
router.register("activities", ActivityLogViewSet, basename="activity")

urlpatterns = [
    path("leads/upload-csv/", CSVUploadView.as_view(), name="leads-upload-csv"),
    path("", include(router.urls)),
]
