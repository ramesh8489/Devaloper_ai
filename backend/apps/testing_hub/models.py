"""Django models for Phase 6: Automated Testing, Failure Analysis & AI Debugging."""

import uuid
from django.conf import settings
from django.db import models


class TestDiscoverySession(models.Model):
    """Record of test framework detection and test file inventory scanning."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey("projects.Project", on_delete=models.CASCADE, related_name="test_discoveries")
    triggered_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="test_discoveries")
    framework = models.CharField(max_length=40, default="pytest")
    framework_version = models.CharField(max_length=64, blank=True, default="")
    status = models.CharField(max_length=32, default="completed")
    test_files = models.JSONField(default=list, blank=True)
    config_files = models.JSONField(default=list, blank=True)
    test_directories = models.JSONField(default=list, blank=True)
    total_test_files = models.IntegerField(default=0)
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Discovery({self.project.name}: {self.framework} [{self.total_test_files} files])"


class TestPlan(models.Model):
    """Structured AI-generated or baseline test plan for a project."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey("projects.Project", on_delete=models.CASCADE, related_name="test_plans")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="test_plans")
    discovery_session = models.ForeignKey(
        TestDiscoverySession,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="plans",
    )
    title = models.CharField(max_length=200, default="Project Test Plan")
    framework = models.CharField(max_length=40, default="pytest")
    plan_data = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=32, default="active")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"TestPlan({self.project.name}: {self.title})"


class TestRun(models.Model):
    """Record of a test execution inside an isolated Docker sandbox."""

    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        PREPARING = "preparing", "Preparing"
        RUNNING = "running", "Running"
        ANALYZING = "analyzing", "Analyzing"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"
        TIMEOUT = "timeout", "Timed Out"
        CANCELLED = "cancelled", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey("projects.Project", on_delete=models.CASCADE, related_name="test_runs")
    triggered_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="test_runs")
    plan = models.ForeignKey(TestPlan, on_delete=models.SET_NULL, null=True, blank=True, related_name="runs")
    framework = models.CharField(max_length=40, default="pytest")
    runtime = models.CharField(max_length=40, default="python3")
    command = models.CharField(max_length=500)
    status = models.CharField(max_length=32, choices=Status.choices, default=Status.QUEUED, db_index=True)
    exit_code = models.IntegerField(null=True, blank=True)
    duration_ms = models.PositiveIntegerField(null=True, blank=True)
    total_tests = models.IntegerField(default=0)
    passed_tests = models.IntegerField(default=0)
    failed_tests = models.IntegerField(default=0)
    skipped_tests = models.IntegerField(default=0)
    error_count = models.IntegerField(default=0)
    stdout = models.TextField(blank=True, default="")
    stderr = models.TextField(blank=True, default="")
    container_id = models.CharField(max_length=128, blank=True, default="")
    is_timeout = models.BooleanField(default=False)
    selected_test_files = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"TestRun({self.project.name}: {self.command} [{self.status}])"


class TestCaseResult(models.Model):
    """Detailed result for an individual test case inside a TestRun."""

    class Status(models.TextChoices):
        PASSED = "passed", "Passed"
        FAILED = "failed", "Failed"
        SKIPPED = "skipped", "Skipped"
        ERROR = "error", "Error"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    test_run = models.ForeignKey(TestRun, on_delete=models.CASCADE, related_name="test_cases")
    name = models.CharField(max_length=255)
    class_name = models.CharField(max_length=255, blank=True, default="")
    file_path = models.CharField(max_length=500, blank=True, default="")
    line_number = models.IntegerField(null=True, blank=True)
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.PASSED, db_index=True)
    duration_ms = models.PositiveIntegerField(null=True, blank=True)
    error_message = models.TextField(blank=True, default="")
    stack_trace = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["test_run", "status", "name"]

    def __str__(self) -> str:
        return f"TestCase({self.name} [{self.status}])"


class DebuggingSession(models.Model):
    """Session managing iterative failure diagnosis, repair proposals, and re-verification."""

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        COMPLETED = "completed", "Completed"
        EXHAUSTED = "exhausted", "Max Attempts Exhausted"
        CANCELLED = "cancelled", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey("projects.Project", on_delete=models.CASCADE, related_name="debugging_sessions")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="debugging_sessions")
    initial_test_run = models.ForeignKey(TestRun, on_delete=models.CASCADE, related_name="debug_sessions")
    status = models.CharField(max_length=32, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    max_attempts = models.IntegerField(default=3)
    attempts_count = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"DebuggingSession({self.project.name} [{self.status}] {self.attempts_count}/{self.max_attempts})"


class FailureAnalysis(models.Model):
    """Diagnostic analysis of a specific test failure produced by AI."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    debugging_session = models.ForeignKey(DebuggingSession, on_delete=models.CASCADE, related_name="analyses")
    test_case = models.ForeignKey(TestCaseResult, on_delete=models.CASCADE, related_name="analyses")
    failure_summary = models.TextField()
    root_cause_hypothesis = models.TextField()
    relevant_source_file = models.CharField(max_length=500, blank=True, default="")
    relevant_function = models.CharField(max_length=200, blank=True, default="")
    error_location = models.CharField(max_length=200, blank=True, default="")
    stack_trace_interpretation = models.TextField(blank=True, default="")
    suggested_correction = models.TextField(blank=True, default="")
    confidence_level = models.CharField(max_length=32, default="medium")
    potential_side_effects = models.JSONField(default=list, blank=True)
    supporting_evidence = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Analysis({self.test_case.name}: {self.confidence_level})"


class RepairProposal(models.Model):
    """Controlled code change proposal ready for user review, diff inspection, and approval."""

    class Status(models.TextChoices):
        PROPOSED = "proposed", "Proposed"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        APPLIED = "applied", "Applied"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    debugging_session = models.ForeignKey(DebuggingSession, on_delete=models.CASCADE, related_name="proposals")
    failure_analysis = models.ForeignKey(
        FailureAnalysis,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="proposals",
    )
    proposal_number = models.IntegerField(default=1)
    status = models.CharField(max_length=32, choices=Status.choices, default=Status.PROPOSED, db_index=True)
    proposed_files = models.JSONField(default=list, blank=True)  # [{path, operation, content, proposed_hash}]
    diffs = models.JSONField(default=list, blank=True)  # [{path, operation, unified_diff, ...}]
    approved_hashes = models.JSONField(default=dict, blank=True)  # {path: hash}
    decision_notes = models.TextField(blank=True, default="")
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approved_repairs",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["debugging_session", "proposal_number"]

    def __str__(self) -> str:
        return f"RepairProposal(#{self.proposal_number} [{self.status}])"


class RepairAttempt(models.Model):
    """Historical record linking an applied repair proposal to its before and after test runs."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    debugging_session = models.ForeignKey(DebuggingSession, on_delete=models.CASCADE, related_name="attempts")
    proposal = models.ForeignKey(RepairProposal, on_delete=models.CASCADE, related_name="attempts")
    attempt_number = models.IntegerField(default=1)
    before_test_run = models.ForeignKey(TestRun, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    after_test_run = models.ForeignKey(TestRun, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    success = models.BooleanField(default=False)
    notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["debugging_session", "attempt_number"]

    def __str__(self) -> str:
        return f"RepairAttempt(#{self.attempt_number}: {'success' if self.success else 'failed'})"
