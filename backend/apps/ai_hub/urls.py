from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.ai_hub.views import (
    AIModelListView,
    AIProviderViewSet,
    AgentListView,
    AgentTaskListCreateView,
    ArchitectureGenerationView,
    ContextPreviewView,
    ConversationMessagesView,
    ConversationStreamView,
    ConversationViewSet,
    DevelopmentPlanningView,
    ExecutionModeView,
    RequirementsAnalysisView,
)

router = DefaultRouter()
router.register(r"providers", AIProviderViewSet, basename="ai-provider")
router.register(r"conversations", ConversationViewSet, basename="ai-conversation")

ai_urlpatterns = [
    path("", include(router.urls)),
    path("models/", AIModelListView.as_view(), name="ai-models"),
    path("execution-mode/", ExecutionModeView.as_view(), name="ai-execution-mode"),
    path("context/preview/", ContextPreviewView.as_view(), name="ai-context-preview"),
    path(
        "conversations/<uuid:conversation_id>/messages/",
        ConversationMessagesView.as_view(),
        name="conversation-messages",
    ),
    path(
        "conversations/<uuid:conversation_id>/stream/",
        ConversationStreamView.as_view(),
        name="conversation-stream",
    ),
    path(
        "intelligence/requirements/",
        RequirementsAnalysisView.as_view(),
        name="intelligence-requirements",
    ),
    path(
        "intelligence/architecture/",
        ArchitectureGenerationView.as_view(),
        name="intelligence-architecture",
    ),
    path(
        "intelligence/plan/",
        DevelopmentPlanningView.as_view(),
        name="intelligence-plan",
    ),
]

agent_urlpatterns = [
    path("", AgentListView.as_view(), name="agent-list"),
    path("tasks/", AgentTaskListCreateView.as_view(), name="agent-task-list"),
]
