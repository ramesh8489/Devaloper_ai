from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.ai_hub.views import (
    AIModelListView,
    AIProviderViewSet,
    AgentListView,
    AgentTaskListCreateView,
)

router = DefaultRouter()
router.register(r"providers", AIProviderViewSet, basename="ai-provider")

ai_urlpatterns = [
    path("", include(router.urls)),
    path("models/", AIModelListView.as_view(), name="ai-models"),
]

agent_urlpatterns = [
    path("", AgentListView.as_view(), name="agent-list"),
    path("tasks/", AgentTaskListCreateView.as_view(), name="agent-task-list"),
]

