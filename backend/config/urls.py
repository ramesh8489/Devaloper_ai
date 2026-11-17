from django.contrib import admin
from django.urls import include, path
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from apps.ai_hub.urls import agent_urlpatterns, ai_urlpatterns, codegen_urlpatterns, orchestration_urlpatterns
from apps.preview_hub.urls import browser_urlpatterns, preview_urlpatterns
from apps.security_hub.urls import security_urlpatterns
from apps.testing_hub.urls import debug_urlpatterns, testing_urlpatterns
from apps.vcs_hub.urls import vcs_urlpatterns
from apps.workspace.urls import execution_urlpatterns, workspace_urlpatterns
from config.responses import api_success


class HealthCheckView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return api_success({"status": "healthy", "service": "devforge-ai-backend", "phase": 10})


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", HealthCheckView.as_view(), name="api-health"),
    path("api/auth/", include("apps.accounts.urls")),
    path("api/projects/", include("apps.projects.urls")),
    path("api/ai/", include(ai_urlpatterns)),
    path("api/agents/", include(agent_urlpatterns)),
    path("api/orchestration/", include(orchestration_urlpatterns)),
    path("api/codegen/", include(codegen_urlpatterns)),
    path("api/workspace/", include(workspace_urlpatterns)),
    path("api/executions/", include(execution_urlpatterns)),
    path("api/testing/", include(testing_urlpatterns)),
    path("api/debug/", include(debug_urlpatterns)),
    path("api/preview/", include(preview_urlpatterns)),
    path("api/browser/", include(browser_urlpatterns)),
    path("api/vcs/", include(vcs_urlpatterns)),
    path("api/security/", include(security_urlpatterns)),
]

