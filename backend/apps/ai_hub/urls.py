from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.ai_hub.codegen_views import (
    CodeGenerationApplyView,
    CodeGenerationApprovalView,
    CodeGenerationDiffView,
    CodeGenerationGenerateView,
    CodeGenerationPlanView,
    CodeGenerationSessionDetailView,
    CodeGenerationSessionListCreateView,
    CodeGenerationStreamView,
)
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
    OrchestrationStreamView,
    OrchestrationWorkflowViewSet,
    RequirementsAnalysisView,
)

router = DefaultRouter()
router.register(r"providers", AIProviderViewSet, basename="ai-provider")
router.register(r"conversations", ConversationViewSet, basename="ai-conversation")
router.register(r"orchestration/workflows", OrchestrationWorkflowViewSet, basename="orchestration-workflow")

ai_urlpatterns = [
    path("", include(router.urls)),
    path(
        "orchestration/workflows/<uuid:pk>/stream/",
        OrchestrationStreamView.as_view(),
        name="orchestration-workflow-stream",
    ),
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

orchestration_router = DefaultRouter()
orchestration_router.register(r"workflows", OrchestrationWorkflowViewSet, basename="standalone-orchestration-workflow")

orchestration_urlpatterns = [
    path("", include(orchestration_router.urls)),
    path(
        "workflows/<uuid:pk>/stream/",
        OrchestrationStreamView.as_view(),
        name="standalone-orchestration-workflow-stream",
    ),
]

codegen_urlpatterns = [
    path("sessions/", CodeGenerationSessionListCreateView.as_view(), name="codegen-session-list-create"),
    path("sessions/<uuid:session_id>/", CodeGenerationSessionDetailView.as_view(), name="codegen-session-detail"),
    path("sessions/<uuid:session_id>/plan/", CodeGenerationPlanView.as_view(), name="codegen-session-plan"),
    path("sessions/<uuid:session_id>/generate/", CodeGenerationGenerateView.as_view(), name="codegen-session-generate"),
    path("sessions/<uuid:session_id>/stream/", CodeGenerationStreamView.as_view(), name="codegen-session-stream"),
    path("sessions/<uuid:session_id>/diff/", CodeGenerationDiffView.as_view(), name="codegen-session-diff"),
    path("sessions/<uuid:session_id>/approve/", CodeGenerationApprovalView.as_view(), name="codegen-session-approve"),
    path("sessions/<uuid:session_id>/apply/", CodeGenerationApplyView.as_view(), name="codegen-session-apply"),
]


