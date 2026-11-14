"""DRF Serializers for Phase 6 Testing and Debugging APIs."""

from __future__ import annotations

from rest_framework import serializers

from apps.testing_hub.models import (
    DebuggingSession,
    FailureAnalysis,
    RepairAttempt,
    RepairProposal,
    TestCaseResult,
    TestDiscoverySession,
    TestPlan,
    TestRun,
)


class TestDiscoverySessionSerializer(serializers.ModelSerializer):
    project_name = serializers.CharField(source="project.name", read_only=True)

    class Meta:
        model = TestDiscoverySession
        fields = (
            "id",
            "project",
            "project_name",
            "framework",
            "framework_version",
            "status",
            "test_files",
            "config_files",
            "test_directories",
            "total_test_files",
            "details",
            "created_at",
        )
        read_only_fields = ("id", "created_at")


class TestPlanSerializer(serializers.ModelSerializer):
    project_name = serializers.CharField(source="project.name", read_only=True)

    class Meta:
        model = TestPlan
        fields = (
            "id",
            "project",
            "project_name",
            "discovery_session",
            "title",
            "framework",
            "plan_data",
            "status",
            "created_at",
        )
        read_only_fields = ("id", "created_at")


class TestCaseResultSerializer(serializers.ModelSerializer):
    class Meta:
        model = TestCaseResult
        fields = (
            "id",
            "test_run",
            "name",
            "class_name",
            "file_path",
            "line_number",
            "status",
            "duration_ms",
            "error_message",
            "stack_trace",
            "created_at",
        )
        read_only_fields = ("id", "created_at")


class TestRunSerializer(serializers.ModelSerializer):
    project_name = serializers.CharField(source="project.name", read_only=True)
    test_cases = TestCaseResultSerializer(many=True, read_only=True)

    class Meta:
        model = TestRun
        fields = (
            "id",
            "project",
            "project_name",
            "plan",
            "framework",
            "runtime",
            "command",
            "status",
            "exit_code",
            "duration_ms",
            "total_tests",
            "passed_tests",
            "failed_tests",
            "skipped_tests",
            "error_count",
            "stdout",
            "stderr",
            "container_id",
            "is_timeout",
            "selected_test_files",
            "test_cases",
            "created_at",
            "completed_at",
        )
        read_only_fields = (
            "id",
            "status",
            "exit_code",
            "duration_ms",
            "total_tests",
            "passed_tests",
            "failed_tests",
            "skipped_tests",
            "error_count",
            "stdout",
            "stderr",
            "container_id",
            "is_timeout",
            "created_at",
            "completed_at",
        )


class FailureAnalysisSerializer(serializers.ModelSerializer):
    test_case_name = serializers.CharField(source="test_case.name", read_only=True)

    class Meta:
        model = FailureAnalysis
        fields = (
            "id",
            "debugging_session",
            "test_case",
            "test_case_name",
            "failure_summary",
            "root_cause_hypothesis",
            "relevant_source_file",
            "relevant_function",
            "error_location",
            "stack_trace_interpretation",
            "suggested_correction",
            "confidence_level",
            "potential_side_effects",
            "supporting_evidence",
            "created_at",
        )
        read_only_fields = ("id", "created_at")


class RepairProposalSerializer(serializers.ModelSerializer):
    class Meta:
        model = RepairProposal
        fields = (
            "id",
            "debugging_session",
            "failure_analysis",
            "proposal_number",
            "status",
            "proposed_files",
            "diffs",
            "approved_hashes",
            "decision_notes",
            "approved_by",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "status", "created_at", "updated_at")


class RepairAttemptSerializer(serializers.ModelSerializer):
    class Meta:
        model = RepairAttempt
        fields = (
            "id",
            "debugging_session",
            "proposal",
            "attempt_number",
            "before_test_run",
            "after_test_run",
            "success",
            "notes",
            "created_at",
        )
        read_only_fields = ("id", "created_at")


class DebuggingSessionSerializer(serializers.ModelSerializer):
    project_name = serializers.CharField(source="project.name", read_only=True)
    analyses = FailureAnalysisSerializer(many=True, read_only=True)
    proposals = RepairProposalSerializer(many=True, read_only=True)
    attempts = RepairAttemptSerializer(many=True, read_only=True)

    class Meta:
        model = DebuggingSession
        fields = (
            "id",
            "project",
            "project_name",
            "initial_test_run",
            "status",
            "max_attempts",
            "attempts_count",
            "analyses",
            "proposals",
            "attempts",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")


# Request validation schemas
class DiscoverTestsRequestSerializer(serializers.Serializer):
    project_id = serializers.UUIDField(required=True)


class CreateTestPlanRequestSerializer(serializers.Serializer):
    project_id = serializers.UUIDField(required=True)
    discovery_session_id = serializers.UUIDField(required=False, allow_null=True)
    model_id = serializers.CharField(required=False, allow_blank=True, default="")


class TriggerTestRunRequestSerializer(serializers.Serializer):
    project_id = serializers.UUIDField(required=True)
    plan_id = serializers.UUIDField(required=False, allow_null=True)
    framework = serializers.CharField(required=False, default="")
    selected_test_files = serializers.ListField(
        child=serializers.CharField(),
        required=False,
        default=list,
    )
    custom_args = serializers.ListField(
        child=serializers.CharField(),
        required=False,
        default=list,
    )
    timeout_seconds = serializers.IntegerField(
        required=False,
        default=60,
        min_value=5,
        max_value=180,
    )


class CreateDebugSessionRequestSerializer(serializers.Serializer):
    project_id = serializers.UUIDField(required=True)
    test_run_id = serializers.UUIDField(required=True)
    max_attempts = serializers.IntegerField(required=False, default=3, min_value=1, max_value=5)


class AnalyzeFailureRequestSerializer(serializers.Serializer):
    test_case_id = serializers.UUIDField(required=True)
    model_id = serializers.CharField(required=False, allow_blank=True, default="")


class CreateRepairProposalRequestSerializer(serializers.Serializer):
    failure_analysis_id = serializers.UUIDField(required=True)
    model_id = serializers.CharField(required=False, allow_blank=True, default="")


class DecisionRequestSerializer(serializers.Serializer):
    decision_notes = serializers.CharField(required=False, allow_blank=True, default="")
