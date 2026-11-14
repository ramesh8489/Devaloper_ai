"""URL Routing for Phase 6 Testing and Debugging APIs."""

from django.urls import path

from apps.testing_hub.views import (
    DebuggingSessionCancelView,
    DebuggingSessionDetailView,
    DebuggingSessionListCreateView,
    DiscoverTestsView,
    FailureAnalyzeView,
    FrameworksListView,
    RepairApproveView,
    RepairDiffView,
    RepairProposalCreateView,
    RepairRejectView,
    TestPlanDetailView,
    TestPlanListCreateView,
    TestRunCancelView,
    TestRunDetailView,
    TestRunListCreateView,
    TestRunResultsView,
)

testing_urlpatterns = [
    path("frameworks/", FrameworksListView.as_view(), name="testing-frameworks-list"),
    path("discover/", DiscoverTestsView.as_view(), name="testing-discover"),
    path("plans/", TestPlanListCreateView.as_view(), name="testing-plans-list-create"),
    path("plans/<uuid:plan_id>/", TestPlanDetailView.as_view(), name="testing-plan-detail"),
    path("runs/", TestRunListCreateView.as_view(), name="testing-runs-list-create"),
    path("runs/<uuid:run_id>/", TestRunDetailView.as_view(), name="testing-run-detail"),
    path("runs/<uuid:run_id>/results/", TestRunResultsView.as_view(), name="testing-run-results"),
    path("runs/<uuid:run_id>/cancel/", TestRunCancelView.as_view(), name="testing-run-cancel"),
]

debug_urlpatterns = [
    path("sessions/", DebuggingSessionListCreateView.as_view(), name="debug-sessions-list-create"),
    path("sessions/<uuid:session_id>/", DebuggingSessionDetailView.as_view(), name="debug-session-detail"),
    path("sessions/<uuid:session_id>/cancel/", DebuggingSessionCancelView.as_view(), name="debug-session-cancel"),
    path("sessions/<uuid:session_id>/analyze/", FailureAnalyzeView.as_view(), name="debug-failure-analyze"),
    path("sessions/<uuid:session_id>/repair-proposals/", RepairProposalCreateView.as_view(), name="debug-repair-proposal-create"),
    path("repairs/<uuid:repair_id>/diff/", RepairDiffView.as_view(), name="debug-repair-diff"),
    path("repairs/<uuid:repair_id>/approve/", RepairApproveView.as_view(), name="debug-repair-approve"),
    path("repairs/<uuid:repair_id>/reject/", RepairRejectView.as_view(), name="debug-repair-reject"),
]
