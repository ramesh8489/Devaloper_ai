"""Service layer for Phase 6 Testing, Failure Analysis & AI Debugging."""

from __future__ import annotations

import logging
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from ai_engine.code_generation.workspace_manager import WorkspaceManager
from ai_engine.execution import (
    DockerAvailabilityChecker,
    DockerCLIAdapter,
    DockerUnavailableError,
    ExecutionManager,
    ExecutionRequest,
    ExecutionStatus,
    LinuxContainersUnsupportedError,
    SandboxPolicy,
)
from ai_engine.testing import (
    CodeRepairer,
    DebuggingCoordinator,
    FailureAnalysisResult,
    FailureAnalyzer,
    FrameworkDetector,
    ParsedTestResults,
    RepairLimitExceededError,
    TestCaseResultItem,
    TestCaseStatus,
    TestDiscoveryService,
    TestFrameworkType,
    TestInventory,
    TestPlanDoc,
    TestPlanner,
    TestResultParser,
)
from apps.ai_hub.services import build_user_model_router
from apps.audit.services import log_audit_event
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

logger = logging.getLogger(__name__)

# Shared execution manager
_exec_manager: ExecutionManager | None = None


def get_exec_manager() -> ExecutionManager:
    global _exec_manager
    if _exec_manager is None:
        _exec_manager = ExecutionManager()
    return _exec_manager


def discover_project_tests(project, user, request=None) -> TestDiscoverySession:
    """Discovers test frameworks and test files inside project workspace."""
    workspace = WorkspaceManager(str(project.id))
    service = TestDiscoveryService(workspace)
    inventory = service.discover()

    session = TestDiscoverySession.objects.create(
        project=project,
        triggered_by=user,
        framework=inventory.detected_framework.value,
        framework_version=inventory.framework_version,
        status="completed" if inventory.is_supported else "unsupported",
        test_files=[t.model_dump() for t in inventory.test_files],
        config_files=inventory.config_files,
        test_directories=inventory.test_directories,
        total_test_files=inventory.total_test_files,
        details={
            "detection_notes": inventory.detection_notes,
            "missing_configurations": inventory.missing_configurations,
            "is_supported": inventory.is_supported,
        },
    )

    log_audit_event(
        action="testing.discover",
        resource_type="TestDiscoverySession",
        resource_id=str(session.id),
        actor=user,
        request=request,
        details={
            "project_id": str(project.id),
            "framework": session.framework,
            "total_files": session.total_test_files,
        },
    )
    return session


def generate_project_test_plan(
    project,
    user,
    discovery_session_id=None,
    model_id: str | None = None,
    request=None,
) -> TestPlan:
    """Generates an AI-backed structured test plan for the project."""
    workspace = WorkspaceManager(str(project.id))

    # Retrieve or run discovery
    inventory = None
    disc_session = None
    if discovery_session_id:
        disc_session = get_object_or_404(
            TestDiscoverySession,
            id=discovery_session_id,
            project=project,
        )
        inventory = TestDiscoveryService(workspace).discover()
    else:
        disc_session = discover_project_tests(project, user, request=request)
        inventory = TestDiscoveryService(workspace).discover()

    # Build router
    router = None
    try:
        router, _, _ = build_user_model_router(
            user=user,
            preferred_model_id=model_id,
            project=project,
        )
    except Exception as exc:
        logger.warning("Could not build user model router (%s); falling back to deterministic planner.", exc)

    planner = TestPlanner(router=router)
    plan_doc = planner.generate_plan(
        project_name=project.name,
        inventory=inventory,
        project_description=project.description or "",
        model_id=model_id,
    )

    plan = TestPlan.objects.create(
        project=project,
        created_by=user,
        discovery_session=disc_session,
        title=f"{project.name} Test Plan",
        framework=plan_doc.detected_framework,
        plan_data=plan_doc.model_dump(),
        status="active",
    )

    log_audit_event(
        action="testing.plan_created",
        resource_type="TestPlan",
        resource_id=str(plan.id),
        actor=user,
        request=request,
        details={"project_id": str(project.id), "framework": plan.framework},
    )
    return plan


def execute_project_tests(
    project,
    user,
    plan_id=None,
    framework_str: str = "",
    selected_test_files: list[str] | None = None,
    custom_args: list[str] | None = None,
    timeout_seconds: int = 60,
    request=None,
) -> TestRun:
    """
    Executes project tests inside a hardened Docker sandbox.
    CRITICAL: Never executes tests on the Windows host.
    """
    manager = get_exec_manager()
    daemon_status = manager.get_daemon_status()
    if not daemon_status.is_available:
        raise ValidationError(
            {"docker": f"Docker daemon is offline: {daemon_status.error_detail}. Cannot execute tests."}
        )
    if not daemon_status.is_linux:
        raise ValidationError(
            {"docker": "Docker daemon is not running Linux containers. DevForge requires Linux containers."}
        )

    workspace = WorkspaceManager(str(project.id))

    # Resolve framework
    resolved_fw = None
    if framework_str:
        try:
            resolved_fw = TestFrameworkType(framework_str.lower())
        except ValueError:
            pass

    if not resolved_fw:
        resolved_fw, _, _, _ = FrameworkDetector.detect_framework(workspace)

    # Determine runtime image
    runtime = "python3"
    if resolved_fw in (TestFrameworkType.VITEST, TestFrameworkType.JEST, TestFrameworkType.NPM_TEST):
        runtime = "node20"

    # Assemble test command vector
    command_vector = FrameworkDetector.get_default_command(
        resolved_fw,
        target_files=selected_test_files,
    )
    if custom_args:
        command_vector.extend([str(a).strip() for a in custom_args if str(a).strip()])

    command_str = " ".join(command_vector)

    # Determine resource limits from project config or defaults
    config = getattr(project, "configuration", None)
    memory_mb = getattr(config, "docker_memory_mb", 256) if config else 256
    cpu_limit = float(getattr(config, "docker_cpu_limit", 0.5)) if config else 0.5

    policy = SandboxPolicy(
        memory_limit_mb=max(64, min(memory_mb, 1024)),
        cpu_quota=max(0.1, min(cpu_limit, 2.0)),
        timeout_seconds=max(5, min(timeout_seconds, 180)),
    )
    manager.sandbox.policy = policy

    plan_obj = None
    if plan_id:
        plan_obj = TestPlan.objects.filter(id=plan_id, project=project).first()

    # Create TestRun record
    test_run = TestRun.objects.create(
        project=project,
        triggered_by=user,
        plan=plan_obj,
        framework=resolved_fw.value,
        runtime=runtime,
        command=command_str[:500],
        status=TestRun.Status.RUNNING,
        selected_test_files=selected_test_files or [],
    )

    log_audit_event(
        action="testing.run_started",
        resource_type="TestRun",
        resource_id=str(test_run.id),
        actor=user,
        request=request,
        details={
            "project_id": str(project.id),
            "command": test_run.command,
            "runtime": runtime,
        },
    )

    exec_req = ExecutionRequest(
        execution_id=str(test_run.id),
        project_id=str(project.id),
        runtime=runtime,
        custom_command=command_vector,
        timeout_seconds=policy.timeout_seconds,
    )

    try:
        res = manager.execute(exec_req, workspace=workspace)

        # Parse test results
        parsed: ParsedTestResults = TestResultParser.parse(
            framework=resolved_fw,
            stdout=res.stdout,
            stderr=res.stderr,
            exit_code=res.exit_code or 0,
            duration_ms=res.duration_ms,
        )

        test_run.exit_code = res.exit_code
        test_run.duration_ms = res.duration_ms
        test_run.stdout = res.stdout
        test_run.stderr = res.stderr
        test_run.container_id = res.container_id
        test_run.is_timeout = res.is_timeout
        test_run.total_tests = parsed.total_tests
        test_run.passed_tests = parsed.passed_tests
        test_run.failed_tests = parsed.failed_tests
        test_run.skipped_tests = parsed.skipped_tests
        test_run.error_count = parsed.error_count
        test_run.completed_at = timezone.now()

        if res.is_timeout:
            test_run.status = TestRun.Status.TIMEOUT
        elif res.status == ExecutionStatus.CANCELLED:
            test_run.status = TestRun.Status.CANCELLED
        elif parsed.failed_tests == 0 and parsed.error_count == 0 and res.exit_code == 0:
            test_run.status = TestRun.Status.COMPLETED
        else:
            test_run.status = TestRun.Status.FAILED

        test_run.save()

        # Save individual TestCaseResult records
        case_models = [
            TestCaseResult(
                test_run=test_run,
                name=tc.name,
                class_name=tc.class_name,
                file_path=tc.file_path,
                line_number=tc.line_number,
                status=tc.status.value,
                duration_ms=tc.duration_ms,
                error_message=tc.error_message,
                stack_trace=tc.stack_trace,
            )
            for tc in parsed.test_cases
        ]
        if case_models:
            TestCaseResult.objects.bulk_create(case_models)

        log_audit_event(
            action="testing.run_completed",
            resource_type="TestRun",
            resource_id=str(test_run.id),
            actor=user,
            request=request,
            details={
                "project_id": str(project.id),
                "status": test_run.status,
                "passed": test_run.passed_tests,
                "failed": test_run.failed_tests,
            },
        )
        return test_run

    except Exception as exc:
        logger.error("Test execution failed for %s: %s", test_run.id, exc)
        test_run.status = TestRun.Status.FAILED
        test_run.stderr = str(exc)
        test_run.completed_at = timezone.now()
        test_run.save()
        raise


def cancel_test_run(test_run: TestRun, user, request=None) -> bool:
    """Cancels an in-flight test container."""
    manager = get_exec_manager()
    success = manager.cancel(str(test_run.id))
    test_run.status = TestRun.Status.CANCELLED
    test_run.completed_at = timezone.now()
    test_run.save()

    log_audit_event(
        action="testing.run_cancelled",
        resource_type="TestRun",
        resource_id=str(test_run.id),
        actor=user,
        request=request,
        details={"project_id": str(test_run.project.id)},
    )
    return success


def create_debugging_session(
    project,
    user,
    test_run_id,
    max_attempts: int = 3,
    request=None,
) -> DebuggingSession:
    """Initializes a controlled debugging session targeting a failed test run."""
    test_run = get_object_or_404(TestRun, id=test_run_id, project=project)
    if test_run.status not in (TestRun.Status.FAILED, TestRun.Status.TIMEOUT):
        if test_run.failed_tests == 0 and test_run.error_count == 0 and test_run.exit_code == 0:
            raise ValidationError(
                {"test_run": "Selected test run has no recorded failures. Debugging session requires failed tests."}
            )

    session = DebuggingSession.objects.create(
        project=project,
        user=user,
        initial_test_run=test_run,
        status=DebuggingSession.Status.ACTIVE,
        max_attempts=max(1, min(max_attempts, 5)),
        attempts_count=0,
    )

    log_audit_event(
        action="debug.session_created",
        resource_type="DebuggingSession",
        resource_id=str(session.id),
        actor=user,
        request=request,
        details={"project_id": str(project.id), "initial_test_run_id": str(test_run.id)},
    )
    return session


def analyze_failure_case(
    debugging_session: DebuggingSession,
    test_case_id,
    user,
    model_id: str | None = None,
    request=None,
) -> FailureAnalysis:
    """Performs AI diagnostic failure analysis on an individual failed test case."""
    test_case = get_object_or_404(
        TestCaseResult,
        id=test_case_id,
        test_run__project=debugging_session.project,
    )
    workspace = WorkspaceManager(str(debugging_session.project.id))

    router = None
    try:
        router, _, _ = build_user_model_router(
            user=user,
            preferred_model_id=model_id,
            project=debugging_session.project,
        )
    except Exception as exc:
        logger.warning("Could not build router for failure analysis: %s", exc)

    analyzer = FailureAnalyzer(router=router)
    item = TestCaseResultItem(
        name=test_case.name,
        class_name=test_case.class_name,
        file_path=test_case.file_path,
        line_number=test_case.line_number,
        status=TestCaseStatus(test_case.status),
        duration_ms=test_case.duration_ms or 0,
        error_message=test_case.error_message,
        stack_trace=test_case.stack_trace,
    )

    result: FailureAnalysisResult = analyzer.analyze_failure(
        test_case=item,
        workspace=workspace,
        model_id=model_id,
    )

    analysis = FailureAnalysis.objects.create(
        debugging_session=debugging_session,
        test_case=test_case,
        failure_summary=result.failure_summary,
        root_cause_hypothesis=result.root_cause_hypothesis,
        relevant_source_file=result.relevant_source_file,
        relevant_function=result.relevant_function_or_module,
        error_location=result.error_location,
        stack_trace_interpretation=result.stack_trace_interpretation,
        suggested_correction=result.suggested_correction,
        confidence_level=result.confidence_level,
        potential_side_effects=result.potential_side_effects,
        supporting_evidence=result.supporting_evidence,
    )

    log_audit_event(
        action="debug.failure_analyzed",
        resource_type="FailureAnalysis",
        resource_id=str(analysis.id),
        actor=user,
        request=request,
        details={"test_case": test_case.name, "confidence": analysis.confidence_level},
    )
    return analysis


def create_repair_proposal(
    debugging_session: DebuggingSession,
    failure_analysis_id,
    user,
    model_id: str | None = None,
    request=None,
) -> RepairProposal:
    """Generates a structured, unified-diff-backed code repair proposal without applying it."""
    # Enforce loop bounds
    DebuggingCoordinator.verify_attempt_limit(
        current_attempts=debugging_session.attempts_count,
        max_attempts=debugging_session.max_attempts,
    )

    analysis = get_object_or_404(
        FailureAnalysis,
        id=failure_analysis_id,
        debugging_session=debugging_session,
    )
    workspace = WorkspaceManager(str(debugging_session.project.id))

    router = None
    try:
        router, _, _ = build_user_model_router(
            user=user,
            preferred_model_id=model_id,
            project=debugging_session.project,
        )
    except Exception as exc:
        logger.warning("Could not build router for repair proposal: %s", exc)

    repairer = CodeRepairer(router=router)
    analysis_res = FailureAnalysisResult(
        failure_summary=analysis.failure_summary,
        root_cause_hypothesis=analysis.root_cause_hypothesis,
        relevant_source_file=analysis.relevant_source_file,
        relevant_function_or_module=analysis.relevant_function,
        error_location=analysis.error_location,
        stack_trace_interpretation=analysis.stack_trace_interpretation,
        suggested_correction=analysis.suggested_correction,
        confidence_level=analysis.confidence_level,
        potential_side_effects=analysis.potential_side_effects,
        supporting_evidence=analysis.supporting_evidence,
    )

    proposal_num = debugging_session.proposals.count() + 1
    proposal_doc, diffs = repairer.generate_repair_proposal(
        analysis=analysis_res,
        workspace=workspace,
        proposal_number=proposal_num,
        target_test_case=analysis.test_case.name,
        model_id=model_id,
    )

    # Store proposed files and approved hashes
    proposed_files_dict = [c.model_dump() for c in proposal_doc.changes]
    approved_hashes = {c.path: c.proposed_hash for c in proposal_doc.changes}

    proposal = RepairProposal.objects.create(
        debugging_session=debugging_session,
        failure_analysis=analysis,
        proposal_number=proposal_num,
        status=RepairProposal.Status.PROPOSED,
        proposed_files=proposed_files_dict,
        diffs=diffs,
        approved_hashes=approved_hashes,
        decision_notes=proposal_doc.explanation,
    )

    log_audit_event(
        action="debug.repair_proposed",
        resource_type="RepairProposal",
        resource_id=str(proposal.id),
        actor=user,
        request=request,
        details={"proposal_number": proposal_num, "files_count": len(proposed_files_dict)},
    )
    return proposal


@transaction.atomic
def approve_and_apply_repair(
    repair_proposal: RepairProposal,
    user,
    decision_notes: str = "",
    request=None,
) -> tuple[RepairProposal, TestRun]:
    """
    Applies user-approved code repair atomically to workspace, then re-runs tests in Docker sandbox.
    Explicit user approval is mandatory.
    """
    session = repair_proposal.debugging_session
    DebuggingCoordinator.verify_attempt_limit(
        current_attempts=session.attempts_count,
        max_attempts=session.max_attempts,
    )

    workspace = WorkspaceManager(str(session.project.id))

    # Create automatic pre-repair checkpoint before applying changes
    try:
        from apps.vcs_hub.services import create_project_checkpoint
        create_project_checkpoint(
            project=session.project,
            user=user,
            trigger_reason="pre_repair",
            message=f"Automatic checkpoint before applying AI repair proposal #{repair_proposal.proposal_number}",
            associated_id=str(repair_proposal.id),
        )
    except Exception as cp_err:
        logger.warning("Could not create pre-repair checkpoint for proposal %s: %s", repair_proposal.id, cp_err)

    # Apply changes atomically with hash verification
    applied_files = DebuggingCoordinator.apply_approved_repair(
        workspace=workspace,
        proposal_changes=repair_proposal.proposed_files,
        approved_hashes=repair_proposal.approved_hashes,
    )

    repair_proposal.status = RepairProposal.Status.APPLIED
    repair_proposal.approved_by = user
    repair_proposal.decision_notes = decision_notes or repair_proposal.decision_notes
    repair_proposal.save()

    # Determine before run
    before_run = session.initial_test_run

    # Re-execute tests inside isolated Docker sandbox
    target_files = session.initial_test_run.selected_test_files or None
    re_run = execute_project_tests(
        project=session.project,
        user=user,
        plan_id=session.initial_test_run.plan_id,
        framework_str=session.initial_test_run.framework,
        selected_test_files=target_files,
        timeout_seconds=session.initial_test_run.duration_ms or 60,
        request=request,
    )

    is_success = (re_run.status == TestRun.Status.COMPLETED and re_run.failed_tests == 0 and re_run.error_count == 0)

    # Record repair attempt
    attempt = RepairAttempt.objects.create(
        debugging_session=session,
        proposal=repair_proposal,
        attempt_number=session.attempts_count + 1,
        before_test_run=before_run,
        after_test_run=re_run,
        success=is_success,
        notes=f"Re-run completed with {re_run.passed_tests} passed, {re_run.failed_tests} failed.",
    )

    session.attempts_count += 1
    if is_success:
        session.status = DebuggingSession.Status.COMPLETED
    elif session.attempts_count >= session.max_attempts:
        session.status = DebuggingSession.Status.EXHAUSTED
    session.save()

    log_audit_event(
        action="debug.repair_applied",
        resource_type="RepairProposal",
        resource_id=str(repair_proposal.id),
        actor=user,
        request=request,
        details={
            "session_id": str(session.id),
            "applied_files": applied_files,
            "success": is_success,
            "re_run_status": re_run.status,
        },
    )
    return repair_proposal, re_run


def reject_repair_proposal(
    repair_proposal: RepairProposal,
    user,
    decision_notes: str = "",
    request=None,
) -> RepairProposal:
    """Marks a repair proposal as rejected by user without modifying project files."""
    repair_proposal.status = RepairProposal.Status.REJECTED
    repair_proposal.approved_by = user
    repair_proposal.decision_notes = decision_notes
    repair_proposal.save()

    log_audit_event(
        action="debug.repair_rejected",
        resource_type="RepairProposal",
        resource_id=str(repair_proposal.id),
        actor=user,
        request=request,
        details={"session_id": str(repair_proposal.debugging_session_id)},
    )
    return repair_proposal
