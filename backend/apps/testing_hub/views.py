"""API Views for Phase 6 Automated Testing, Failure Analysis & AI-Powered Debugging."""

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.projects.models import Project
from apps.testing_hub.models import (
    DebuggingSession,
    FailureAnalysis,
    RepairProposal,
    TestCaseResult,
    TestDiscoverySession,
    TestPlan,
    TestRun,
)
from apps.testing_hub.serializers import (
    AnalyzeFailureRequestSerializer,
    CreateDebugSessionRequestSerializer,
    CreateRepairProposalRequestSerializer,
    CreateTestPlanRequestSerializer,
    DecisionRequestSerializer,
    DebuggingSessionSerializer,
    DiscoverTestsRequestSerializer,
    FailureAnalysisSerializer,
    RepairProposalSerializer,
    TestCaseResultSerializer,
    TestDiscoverySessionSerializer,
    TestPlanSerializer,
    TestRunSerializer,
    TriggerTestRunRequestSerializer,
)
from apps.testing_hub.services import (
    analyze_failure_case,
    approve_and_apply_repair,
    cancel_test_run,
    create_debugging_session,
    create_repair_proposal,
    discover_project_tests,
    execute_project_tests,
    generate_project_test_plan,
    reject_repair_proposal,
)
from config.responses import api_error, api_success


class FrameworksListView(APIView):
    """Returns supported test frameworks and execution runners."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        frameworks = [
            {
                "id": "pytest",
                "display_name": "pytest (Python)",
                "runtime": "python3",
                "default_command": "python -m pytest -v",
                "config_files": ["pytest.ini", "pyproject.toml", "setup.cfg", "conftest.py"],
                "description": "Leading full-featured Python testing framework.",
            },
            {
                "id": "unittest",
                "display_name": "unittest (Python standard library)",
                "runtime": "python3",
                "default_command": "python -m unittest discover -v",
                "config_files": [],
                "description": "Standard library unit testing framework for Python.",
            },
            {
                "id": "vitest",
                "display_name": "Vitest (JavaScript / TypeScript)",
                "runtime": "node20",
                "default_command": "npx vitest run",
                "config_files": ["vitest.config.ts", "vitest.config.js"],
                "description": "Next-generation fast testing framework powered by Vite.",
            },
            {
                "id": "jest",
                "display_name": "Jest (JavaScript / TypeScript)",
                "runtime": "node20",
                "default_command": "npx jest",
                "config_files": ["jest.config.js", "jest.config.ts"],
                "description": "Delightful JavaScript testing framework.",
            },
            {
                "id": "npm_test",
                "display_name": "npm test",
                "runtime": "node20",
                "default_command": "npm test",
                "config_files": ["package.json"],
                "description": "Standard Node package test script runner.",
            },
        ]
        return api_success(frameworks)


class DiscoverTestsView(APIView):
    """Scans project workspace to discover test framework and test files."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = DiscoverTestsRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        project = get_object_or_404(Project, id=serializer.validated_data["project_id"], owner=request.user)

        session = discover_project_tests(project=project, user=request.user, request=request)
        return api_success(
            TestDiscoverySessionSerializer(session).data,
            message="Test discovery completed.",
            status_code=status.HTTP_201_CREATED,
        )


class TestPlanListCreateView(APIView):
    """Generates an AI-backed structured test plan."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = CreateTestPlanRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        project = get_object_or_404(Project, id=data["project_id"], owner=request.user)

        plan = generate_project_test_plan(
            project=project,
            user=request.user,
            discovery_session_id=data.get("discovery_session_id"),
            model_id=data.get("model_id"),
            request=request,
        )
        return api_success(
            TestPlanSerializer(plan).data,
            message="Test plan generated.",
            status_code=status.HTTP_201_CREATED,
        )


class TestPlanDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, plan_id):
        plan = get_object_or_404(TestPlan, id=plan_id, project__owner=request.user)
        return api_success(TestPlanSerializer(plan).data)


class TestRunListCreateView(APIView):
    """Executes project tests in Docker sandbox or lists historical test runs."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        qs = TestRun.objects.filter(project__owner=request.user).select_related("project")
        project_id = request.query_params.get("project_id")
        if project_id:
            qs = qs.filter(project_id=project_id)
        return api_success(TestRunSerializer(qs[:50], many=True).data)

    def post(self, request):
        serializer = TriggerTestRunRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        project = get_object_or_404(Project, id=data["project_id"], owner=request.user)

        try:
            test_run = execute_project_tests(
                project=project,
                user=request.user,
                plan_id=data.get("plan_id"),
                framework_str=data.get("framework", ""),
                selected_test_files=data.get("selected_test_files", []),
                custom_args=data.get("custom_args", []),
                timeout_seconds=data.get("timeout_seconds", 60),
                request=request,
            )
            return api_success(
                TestRunSerializer(test_run).data,
                message="Test execution completed.",
                status_code=status.HTTP_201_CREATED,
            )
        except Exception as exc:
            return api_error(
                code="test_execution_error",
                message=f"Test execution error: {exc}",
                status_code=status.HTTP_400_BAD_REQUEST,
            )


class TestRunDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, run_id):
        test_run = get_object_or_404(TestRun, id=run_id, project__owner=request.user)
        return api_success(TestRunSerializer(test_run).data)


class TestRunResultsView(APIView):
    """Returns individual test case results for a test run."""

    permission_classes = [IsAuthenticated]

    def get(self, request, run_id):
        test_run = get_object_or_404(TestRun, id=run_id, project__owner=request.user)
        cases = test_run.test_cases.all()
        return api_success(TestCaseResultSerializer(cases, many=True).data)


class TestRunCancelView(APIView):
    """Cancels a running test container."""

    permission_classes = [IsAuthenticated]

    def post(self, request, run_id):
        test_run = get_object_or_404(TestRun, id=run_id, project__owner=request.user)
        cancel_test_run(test_run, user=request.user, request=request)
        return api_success(
            TestRunSerializer(test_run).data,
            message="Test execution cancelled.",
        )


# =========================================================================
# DEBUGGING API VIEWS
# =========================================================================

class DebuggingSessionListCreateView(APIView):
    """Creates a controlled debugging session targeting a failed test run."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        qs = DebuggingSession.objects.filter(project__owner=request.user).select_related("project")
        project_id = request.query_params.get("project_id")
        if project_id:
            qs = qs.filter(project_id=project_id)
        return api_success(DebuggingSessionSerializer(qs[:30], many=True).data)

    def post(self, request):
        serializer = CreateDebugSessionRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        project = get_object_or_404(Project, id=data["project_id"], owner=request.user)

        session = create_debugging_session(
            project=project,
            user=request.user,
            test_run_id=data["test_run_id"],
            max_attempts=data.get("max_attempts", 3),
            request=request,
        )
        return api_success(
            DebuggingSessionSerializer(session).data,
            message="Debugging session created.",
            status_code=status.HTTP_201_CREATED,
        )


class DebuggingSessionDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, session_id):
        session = get_object_or_404(
            DebuggingSession.objects.prefetch_related("analyses", "proposals", "attempts"),
            id=session_id,
            project__owner=request.user,
        )
        return api_success(DebuggingSessionSerializer(session).data)


class DebuggingSessionCancelView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, session_id):
        session = get_object_or_404(DebuggingSession, id=session_id, project__owner=request.user)
        session.status = DebuggingSession.Status.CANCELLED
        session.save()
        return api_success(DebuggingSessionSerializer(session).data, message="Debugging session cancelled.")


class FailureAnalyzeView(APIView):
    """Triggers AI failure diagnosis for a failed test case."""

    permission_classes = [IsAuthenticated]

    def post(self, request, session_id):
        session = get_object_or_404(DebuggingSession, id=session_id, project__owner=request.user)
        serializer = AnalyzeFailureRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        analysis = analyze_failure_case(
            debugging_session=session,
            test_case_id=data["test_case_id"],
            user=request.user,
            model_id=data.get("model_id"),
            request=request,
        )
        return api_success(
            FailureAnalysisSerializer(analysis).data,
            message="Failure analysis complete.",
            status_code=status.HTTP_201_CREATED,
        )


class RepairProposalCreateView(APIView):
    """Generates an AI code repair proposal with unified diffs without modifying files."""

    permission_classes = [IsAuthenticated]

    def post(self, request, session_id):
        session = get_object_or_404(DebuggingSession, id=session_id, project__owner=request.user)
        serializer = CreateRepairProposalRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        proposal = create_repair_proposal(
            debugging_session=session,
            failure_analysis_id=data["failure_analysis_id"],
            user=request.user,
            model_id=data.get("model_id"),
            request=request,
        )
        return api_success(
            RepairProposalSerializer(proposal).data,
            message="Repair proposal generated.",
            status_code=status.HTTP_201_CREATED,
        )


class RepairDiffView(APIView):
    """Returns the unified diffs and hashes for a repair proposal."""

    permission_classes = [IsAuthenticated]

    def get(self, request, repair_id):
        proposal = get_object_or_404(RepairProposal, id=repair_id, debugging_session__project__owner=request.user)
        return api_success(
            {
                "proposal_id": str(proposal.id),
                "status": proposal.status,
                "diffs": proposal.diffs,
                "approved_hashes": proposal.approved_hashes,
                "decision_notes": proposal.decision_notes,
            }
        )


class RepairApproveView(APIView):
    """User approval action: verifies hashes, atomically applies patch, and re-executes tests."""

    permission_classes = [IsAuthenticated]

    def post(self, request, repair_id):
        proposal = get_object_or_404(RepairProposal, id=repair_id, debugging_session__project__owner=request.user)
        if proposal.status != RepairProposal.Status.PROPOSED:
            return api_error(
                code="invalid_proposal_status",
                message=f"Proposal is in '{proposal.status}' state and cannot be approved.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        serializer = DecisionRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        updated_proposal, re_run = approve_and_apply_repair(
            repair_proposal=proposal,
            user=request.user,
            decision_notes=serializer.validated_data.get("decision_notes", ""),
            request=request,
        )
        return api_success(
            {
                "proposal": RepairProposalSerializer(updated_proposal).data,
                "re_run": TestRunSerializer(re_run).data,
            },
            message="Repair approved, applied, and verified with re-test execution.",
        )


class RepairRejectView(APIView):
    """User rejection action: marks proposal rejected without modifying files."""

    permission_classes = [IsAuthenticated]

    def post(self, request, repair_id):
        proposal = get_object_or_404(RepairProposal, id=repair_id, debugging_session__project__owner=request.user)
        serializer = DecisionRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        updated = reject_repair_proposal(
            repair_proposal=proposal,
            user=request.user,
            decision_notes=serializer.validated_data.get("decision_notes", ""),
            request=request,
        )
        return api_success(
            RepairProposalSerializer(updated).data,
            message="Repair proposal rejected.",
        )
