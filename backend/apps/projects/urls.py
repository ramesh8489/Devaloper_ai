from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.projects.views import DashboardSummaryView, ProjectViewSet

router = DefaultRouter()
router.register(r"", ProjectViewSet, basename="project")

urlpatterns = [
    path("dashboard/summary/", DashboardSummaryView.as_view(), name="dashboard-summary"),
    path("", include(router.urls)),
]

