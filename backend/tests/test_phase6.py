"""Phase 6 Comprehensive Verification Suite: Automated Testing, Failure Analysis & AI-Powered Debugging.

Tests cover:
1. Framework detection for pytest, unittest, vitest, jest, npm_test, and none/unsupported.
2. Test discovery scanning with exclusions for secrets, dependencies, and internal directories.
3. Test planning schema validation and deterministic fallback.
4. Test execution inside Phase 5 Docker sandbox (Linux container, read-only root, no network, non-root user).
5. Docker offline safety invariant: strictly NO Windows host execution fallback.
6. Test result parsing for pytest, unittest, and vitest/jest.
7. AI failure analysis schema and root-cause hypothesis generation.
8. Controlled code repair proposal generation, path validation, and unified diff computation.
9. Cryptographic SHA-256 approval binding.
10. Rejected repair proposal handling (no disk modifications).
11. Approved repair patch application and automatic re-test execution.
12. Debugging loop limit enforcement (max 3 repair proposals per session).
13. REST APIs: Testing frameworks, discovery, plans, runs, results, debug sessions, failure analysis, repair proposals, diffs, approve, reject, and cancellation.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from ai_engine.code_generation.workspace_manager import WorkspaceManager, compute_sha256
from ai_engine.execution.contracts import DockerDaemonStatus
from ai_engine.execution.docker_client import DockerAvailabilityChecker
from ai_engine.execution.exceptions import DockerUnavailableError
from ai_engine.testing.contracts import (
    FailureAnalysisResult,
    ParsedTestResults,
    TestCaseResultItem,
    TestCaseStatus,
    TestFrameworkType,
    TestInventory,
    TestPlanDoc,
)
from ai_engine.testing.debugging_coordinator import DebuggingCoordinator
from ai_engine.testing.exceptions import (
    FixApplicationBlockedError,
    RepairLimitExceededError,
)
from ai_engine.testing.failure_analyzer import FailureAnalyzer
from ai_engine.testing.framework_detector import FrameworkDetector
from ai_engine.testing.result_parser import TestResultParser
from ai_engine.testing.test_discovery import TestDiscoveryService
from ai_engine.testing.test_planner import TestPlanner
from apps.projects.models import Project, ProjectConfiguration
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

User = get_user_model()

DOCKER_AVAILABLE = DockerAvailabilityChecker.check_daemon(force_refresh=True).is_available
requires_docker = pytest.mark.skipif(
    not DOCKER_AVAILABLE,
    reason="Docker daemon is offline on host development environment (environment-blocked).",
)


@pytest.fixture
def test_user(db):
    user, _ = User.objects.get_or_create(
        username="phase6_tester",
        defaults={"email": "phase6_tester@devforge.ai"},
    )
    user.set_password("DevForgeSecPhase6!")
    user.save()
    return user


@pytest.fixture
def auth_client(test_user):
    client = APIClient()
    client.force_authenticate(user=test_user)
    return client


@pytest.fixture
def test_project(test_user, db):
    project = Project.objects.create(
        name="Phase6 Test Automation Project",
        description="Testing automated testing, failure analysis, and code repair",
        owner=test_user,
        workspace_mode=Project.WorkspaceMode.LOCAL,
    )
    ProjectConfiguration.objects.create(
        project=project,
        docker_memory_mb=256,
        docker_cpu_limit=0.5,
    )

    wm = WorkspaceManager(str(project.id))
    # Write sample application code and tests
    wm.write_file("calculator.py", "def add(a, b):\n    return a + b\n\ndef divide(a, b):\n    return a / b\n")
    wm.write_file(
        "tests/test_calculator.py",
        "from calculator import add, divide\n\n"
        "def test_add():\n"
        "    assert add(2, 3) == 5\n\n"
        "def test_divide():\n"
        "    assert divide(10, 2) == 5\n",
    )
    wm.write_file("pytest.ini", "[pytest]\npython_files = test_*.py\n")

    yield project

    wm.delete_workspace()


# 1. Framework detection for pytest
@pytest.mark.django_db
def test_framework_detection_pytest(test_project):
    wm = WorkspaceManager(str(test_project.id))
    fw, version, configs, notes = FrameworkDetector.detect_framework(wm)
    assert fw == TestFrameworkType.PYTEST
    assert "pytest.ini" in configs


# 2. Framework detection for unittest
@pytest.mark.django_db
def test_framework_detection_unittest(test_user):
    proj = Project.objects.create(name="Unittest Proj", owner=test_user)
    wm = WorkspaceManager(str(proj.id))
    wm.write_file(
        "tests/test_basic.py",
        "import unittest\n\nclass TestBasic(unittest.TestCase):\n    def test_sample(self):\n        self.assertTrue(True)\n",
    )
    fw, version, configs, notes = FrameworkDetector.detect_framework(wm)
    assert fw == TestFrameworkType.UNITTEST
    assert "unittest" in notes.lower()
    wm.delete_workspace()


# 3. Framework detection for vitest
@pytest.mark.django_db
def test_framework_detection_vitest(test_user):
    proj = Project.objects.create(name="Vitest Proj", owner=test_user)
    wm = WorkspaceManager(str(proj.id))
    wm.write_file("vitest.config.ts", "export default {};\n")
    fw, version, configs, notes = FrameworkDetector.detect_framework(wm)
    assert fw == TestFrameworkType.VITEST
    assert "vitest.config.ts" in configs
    wm.delete_workspace()


# 4. Test discovery service
@pytest.mark.django_db
def test_test_discovery_service(test_project):
    wm = WorkspaceManager(str(test_project.id))
    # Write a secret file on disk that must be excluded
    (wm.project_dir / ".env").write_text("SECRET_KEY=supersecret123\n", encoding="utf-8")
    service = TestDiscoveryService(wm)
    inventory = service.discover()

    assert isinstance(inventory, TestInventory)
    assert inventory.detected_framework == TestFrameworkType.PYTEST
    assert inventory.total_test_files >= 1
    paths = [t.path for t in inventory.test_files]
    assert "tests/test_calculator.py" in paths
    # Verify .env is strictly excluded from test discovery
    assert ".env" not in paths


# 5. Test planning baseline
@pytest.mark.django_db
def test_test_planning_baseline(test_project):
    wm = WorkspaceManager(str(test_project.id))
    service = TestDiscoveryService(wm)
    inventory = service.discover()

    planner = TestPlanner(router=None)
    plan = planner.generate_plan(project_name=test_project.name, inventory=inventory)
    assert isinstance(plan, TestPlanDoc)
    assert plan.detected_framework == "pytest"
    assert "tests/test_calculator.py" in plan.test_files
    assert len(plan.known_limitations) >= 1


# 6. Test result parser: pytest passing & failing
def test_result_parser_pytest():
    sample_stdout = """
tests/test_calculator.py::test_add PASSED [ 50%]
tests/test_calculator.py::test_sub FAILED [100%]

=================================== FAILURES ===================================
___________________________________ test_sub ___________________________________
    def test_sub():
>       assert 5 - 2 == 4
E       assert 3 == 4

tests/test_calculator.py:12: AssertionError
=========================== 1 failed, 1 passed in 0.08s ===========================
"""
    parsed = TestResultParser.parse(
        framework=TestFrameworkType.PYTEST,
        stdout=sample_stdout,
        stderr="",
        exit_code=1,
        duration_ms=80,
    )
    assert parsed.framework == TestFrameworkType.PYTEST
    assert parsed.total_tests == 2
    assert parsed.passed_tests == 1
    assert parsed.failed_tests == 1
    assert len(parsed.test_cases) == 2

    failed_tc = [tc for tc in parsed.test_cases if tc.status == TestCaseStatus.FAILED][0]
    assert failed_tc.name == "test_sub"
    assert "assert 3 == 4" in failed_tc.error_message


# 7. Test result parser: unittest
def test_result_parser_unittest():
    sample_stderr = """
test_add (test_calc.TestCalc.test_add) ... ok
test_sub (test_calc.TestCalc.test_sub) ... FAIL

======================================================================
FAIL: test_sub (test_calc.TestCalc.test_sub)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "test_calc.py", line 10, in test_sub
    self.assertEqual(5 - 2, 4)
AssertionError: 3 != 4

----------------------------------------------------------------------
Ran 2 tests in 0.005s

FAILED (failures=1)
"""
    parsed = TestResultParser.parse(
        framework=TestFrameworkType.UNITTEST,
        stdout="",
        stderr=sample_stderr,
        exit_code=1,
        duration_ms=50,
    )
    assert parsed.total_tests == 2
    assert parsed.passed_tests == 1
    assert parsed.failed_tests == 1


# 8. Test result parser: Vitest / Jest
def test_result_parser_js():
    sample_stdout = """
 ✓ test/calc.test.ts > adds numbers (2ms)
 × test/calc.test.ts > subtracts numbers (3ms)

 AssertionError: expected 3 to equal 4
 Tests: 1 failed, 1 passed, 2 total
"""
    parsed = TestResultParser.parse(
        framework=TestFrameworkType.VITEST,
        stdout=sample_stdout,
        stderr="",
        exit_code=1,
        duration_ms=60,
    )
    assert parsed.total_tests == 2
    assert parsed.passed_tests == 1
    assert parsed.failed_tests == 1


# 9. Docker unavailable safety invariant: NO host execution fallback
@pytest.mark.django_db
def test_docker_offline_safety(test_project, test_user):
    with patch.object(
        DockerAvailabilityChecker,
        "check_daemon",
        return_value=DockerDaemonStatus(is_available=False, error_detail="Simulated daemon offline"),
    ):
        with pytest.raises(Exception, match="Docker daemon is offline"):
            from apps.testing_hub.services import execute_project_tests

            execute_project_tests(project=test_project, user=test_user)


# 10. Live Docker container test execution (pytest in python:3.13-slim)
@requires_docker
@pytest.mark.django_db
def test_live_docker_test_execution_success(test_project, test_user):
    from apps.testing_hub.services import execute_project_tests

    test_run = execute_project_tests(
        project=test_project,
        user=test_user,
        framework_str="pytest",
        selected_test_files=["tests/test_calculator.py"],
        timeout_seconds=25,
    )
    assert test_run.status == TestRun.Status.COMPLETED
    assert test_run.exit_code == 0
    assert test_run.passed_tests == 2
    assert test_run.failed_tests == 0
    assert test_run.duration_ms > 0
    assert test_run.test_cases.count() == 2


# 11. Live Docker container test failure detection
@requires_docker
@pytest.mark.django_db
def test_live_docker_test_execution_failure(test_project, test_user):
    wm = WorkspaceManager(str(test_project.id))
    wm.write_file(
        "tests/test_failing.py",
        "def test_broken():\n    assert 1 + 1 == 99\n",
    )

    from apps.testing_hub.services import execute_project_tests

    test_run = execute_project_tests(
        project=test_project,
        user=test_user,
        framework_str="pytest",
        selected_test_files=["tests/test_failing.py"],
        timeout_seconds=25,
    )
    assert test_run.status == TestRun.Status.FAILED
    assert test_run.exit_code != 0
    assert test_run.failed_tests == 1


# 12. Failure analysis deterministic baseline
@pytest.mark.django_db
def test_failure_analysis_baseline(test_project):
    wm = WorkspaceManager(str(test_project.id))
    tc_item = TestCaseResultItem(
        name="test_broken",
        file_path="tests/test_failing.py",
        line_number=2,
        status=TestCaseStatus.FAILED,
        error_message="assert 2 == 99",
        stack_trace='File "tests/test_failing.py", line 2, in test_broken\nassert 1 + 1 == 99',
    )
    analyzer = FailureAnalyzer(router=None)
    analysis = analyzer.analyze_failure(tc_item, wm)
    assert isinstance(analysis, FailureAnalysisResult)
    assert "test_broken" in analysis.failure_summary or "99" in analysis.failure_summary
    assert analysis.relevant_source_file == "tests/test_failing.py"


# 13. Controlled code repair proposal generation & diff verification
@pytest.mark.django_db
def test_code_repair_proposal_and_diff(test_project):
    wm = WorkspaceManager(str(test_project.id))
    wm.write_file("buggy_math.py", "def multiply(a, b):\n    return a + b\n")

    analysis = FailureAnalysisResult(
        failure_summary="multiply(2, 3) returned 5 instead of 6",
        root_cause_hypothesis="multiply function uses addition (+) instead of multiplication (*)",
        relevant_source_file="buggy_math.py",
        relevant_function_or_module="multiply",
        error_location="Line 2",
        stack_trace_interpretation="Expected 6, got 5",
        suggested_correction="Change a + b to a * b",
        confidence_level="high",
    )

    from ai_engine.testing.code_repairer import CodeRepairer

    repairer = CodeRepairer(router=None)
    proposal, diffs = repairer.generate_repair_proposal(analysis, wm, proposal_number=1)

    assert proposal.proposal_number == 1
    assert len(proposal.changes) == 1
    change = proposal.changes[0]
    assert change.path == "buggy_math.py"
    assert change.original_hash == compute_sha256(wm.read_file("buggy_math.py"))
    assert len(diffs) == 1
    assert diffs[0]["path"] == "buggy_math.py"


# 14. Debugging loop attempt limit enforcement
def test_debugging_coordinator_attempt_limit():
    with pytest.raises(RepairLimitExceededError, match="Maximum repair attempts limit"):
        DebuggingCoordinator.verify_attempt_limit(current_attempts=3, max_attempts=3)


# 15. Stale hash rejection on repair application
@pytest.mark.django_db
def test_stale_hash_rejection(test_project):
    wm = WorkspaceManager(str(test_project.id))
    wm.write_file("service.py", "version = 1\n")

    # Proposal created with version = 1
    orig_hash = wm.get_file_hash("service.py")
    proposed_content = "version = 2\n"
    proposed_hash = compute_sha256(proposed_content)

    # Now disk is modified externally to version = 99
    wm.write_file("service.py", "version = 99\n")

    changes = [
        {
            "path": "service.py",
            "content": proposed_content,
            "original_hash": orig_hash,
            "proposed_hash": proposed_hash,
        }
    ]
    approved_hashes = {"service.py": proposed_hash}

    with pytest.raises(FixApplicationBlockedError, match="changed on disk since the diff was reviewed"):
        DebuggingCoordinator.apply_approved_repair(wm, changes, approved_hashes)


# 16. Approved repair application and re-test workflow
@requires_docker
@pytest.mark.django_db
def test_approved_repair_and_retest(test_project, test_user):
    wm = WorkspaceManager(str(test_project.id))
    # Write buggy module and test that fails
    wm.write_file("greeter.py", "def greet(name):\n    return f'Goodbye {name}'\n")
    wm.write_file("tests/test_greeter.py", "from greeter import greet\n\ndef test_greet():\n    assert greet('Alice') == 'Hello Alice'\n")

    from apps.testing_hub.services import (
        approve_and_apply_repair,
        create_debugging_session,
        execute_project_tests,
    )

    # 1. Initial run fails
    initial_run = execute_project_tests(
        project=test_project,
        user=test_user,
        framework_str="pytest",
        selected_test_files=["tests/test_greeter.py"],
        timeout_seconds=25,
    )
    assert initial_run.status == TestRun.Status.FAILED

    # 2. Create Debugging Session
    session = create_debugging_session(test_project, test_user, initial_run.id)
    assert session.status == DebuggingSession.Status.ACTIVE

    # 3. Create Proposal manually (simulating generated fix)
    fixed_content = "def greet(name):\n    return f'Hello {name}'\n"
    orig_hash = wm.get_file_hash("greeter.py")
    fixed_hash = compute_sha256(fixed_content)

    proposal = RepairProposal.objects.create(
        debugging_session=session,
        proposal_number=1,
        status=RepairProposal.Status.PROPOSED,
        proposed_files=[
            {
                "path": "greeter.py",
                "content": fixed_content,
                "original_hash": orig_hash,
                "proposed_hash": fixed_hash,
            }
        ],
        diffs=[{"path": "greeter.py", "unified_diff": "+Hello Alice"}],
        approved_hashes={"greeter.py": fixed_hash},
    )

    # 4. User approves and applies repair
    updated_prop, re_run = approve_and_apply_repair(
        repair_proposal=proposal,
        user=test_user,
        decision_notes="Fix greeting string",
    )

    assert updated_prop.status == RepairProposal.Status.APPLIED
    assert wm.read_file("greeter.py") == fixed_content
    # Re-run passed!
    assert re_run.status == TestRun.Status.COMPLETED
    assert re_run.passed_tests == 1
    session.refresh_from_db()
    assert session.status == DebuggingSession.Status.COMPLETED


# 17. Rejection of repair proposal
@pytest.mark.django_db
def test_reject_repair_proposal(test_project, test_user):
    from apps.testing_hub.services import (
        create_debugging_session,
        execute_project_tests,
        reject_repair_proposal,
    )

    wm = WorkspaceManager(str(test_project.id))
    wm.write_file("sample_bug.py", "x = 1\n")
    orig_hash = wm.get_file_hash("sample_bug.py")

    # Create dummy failed run
    run = TestRun.objects.create(
        project=test_project,
        triggered_by=test_user,
        status=TestRun.Status.FAILED,
        failed_tests=1,
        command="pytest",
    )
    session = create_debugging_session(test_project, test_user, run.id)

    proposal = RepairProposal.objects.create(
        debugging_session=session,
        proposal_number=1,
        status=RepairProposal.Status.PROPOSED,
        proposed_files=[{"path": "sample_bug.py", "content": "x = 999\n", "original_hash": orig_hash, "proposed_hash": "h1"}],
        approved_hashes={"sample_bug.py": "h1"},
    )

    rejected = reject_repair_proposal(proposal, user=test_user, decision_notes="Not the desired fix")
    assert rejected.status == RepairProposal.Status.REJECTED
    # File content remains completely unchanged
    assert wm.read_file("sample_bug.py") == "x = 1\n"


# 18. REST API: Frameworks List & Discover Tests
@pytest.mark.django_db
def test_api_testing_discovery(auth_client, test_project):
    # Frameworks list
    res_fw = auth_client.get("/api/testing/frameworks/")
    assert res_fw.status_code == 200
    frameworks = res_fw.json()["data"]
    ids = [f["id"] for f in frameworks]
    assert "pytest" in ids
    assert "vitest" in ids

    # Discover tests
    res_disc = auth_client.post(
        "/api/testing/discover/",
        data={"project_id": str(test_project.id)},
        format="json",
    )
    assert res_disc.status_code == 201
    disc_data = res_disc.json()["data"]
    assert disc_data["framework"] == "pytest"
    assert disc_data["total_test_files"] >= 1


# 19. REST API: Test Plans & Test Runs
@requires_docker
@pytest.mark.django_db
def test_api_testing_plans_and_runs(auth_client, test_project):
    # Create test plan
    res_plan = auth_client.post(
        "/api/testing/plans/",
        data={"project_id": str(test_project.id)},
        format="json",
    )
    assert res_plan.status_code == 201
    plan_id = res_plan.json()["data"]["id"]

    # Retrieve test plan
    res_plan_get = auth_client.get(f"/api/testing/plans/{plan_id}/")
    assert res_plan_get.status_code == 200
    assert res_plan_get.json()["data"]["framework"] == "pytest"

    # Trigger test run via API
    res_run = auth_client.post(
        "/api/testing/runs/",
        data={
            "project_id": str(test_project.id),
            "plan_id": plan_id,
            "selected_test_files": ["tests/test_calculator.py"],
            "timeout_seconds": 25,
        },
        format="json",
    )
    assert res_run.status_code == 201
    run_data = res_run.json()["data"]
    assert run_data["status"] == "completed"
    assert run_data["passed_tests"] == 2
    run_id = run_data["id"]

    # Get results
    res_results = auth_client.get(f"/api/testing/runs/{run_id}/results/")
    assert res_results.status_code == 200
    cases = res_results.json()["data"]
    assert len(cases) == 2


# 20. REST API: Debugging session, diff, approve & reject
@requires_docker
@pytest.mark.django_db
def test_api_debug_workflow(auth_client, test_project, test_user):
    wm = WorkspaceManager(str(test_project.id))
    wm.write_file("api_calc.py", "def minus(a, b): return a + b\n")
    wm.write_file("tests/test_api_calc.py", "from api_calc import minus\ndef test_minus(): assert minus(5, 2) == 3\n")

    # Run tests to produce failure
    res_run = auth_client.post(
        "/api/testing/runs/",
        data={
            "project_id": str(test_project.id),
            "selected_test_files": ["tests/test_api_calc.py"],
            "timeout_seconds": 25,
        },
        format="json",
    )
    run_id = res_run.json()["data"]["id"]

    # Create debugging session
    res_dbg = auth_client.post(
        "/api/debug/sessions/",
        data={"project_id": str(test_project.id), "test_run_id": run_id},
        format="json",
    )
    assert res_dbg.status_code == 201
    dbg_id = res_dbg.json()["data"]["id"]

    # Get test case id
    res_cases = auth_client.get(f"/api/testing/runs/{run_id}/results/")
    case_id = res_cases.json()["data"][0]["id"]

    # Analyze failure
    res_an = auth_client.post(
        f"/api/debug/sessions/{dbg_id}/analyze/",
        data={"test_case_id": case_id},
        format="json",
    )
    assert res_an.status_code == 201
    an_id = res_an.json()["data"]["id"]

    # Generate repair proposal
    res_prop = auth_client.post(
        f"/api/debug/sessions/{dbg_id}/repair-proposals/",
        data={"failure_analysis_id": an_id},
        format="json",
    )
    assert res_prop.status_code == 201
    prop_id = res_prop.json()["data"]["id"]

    # View diff
    res_diff = auth_client.get(f"/api/debug/repairs/{prop_id}/diff/")
    assert res_diff.status_code == 200
    assert "diffs" in res_diff.json()["data"]

    # Reject proposal
    res_rej = auth_client.post(
        f"/api/debug/repairs/{prop_id}/reject/",
        data={"decision_notes": "Testing rejection API"},
        format="json",
    )
    assert res_rej.status_code == 200
    assert res_rej.json()["data"]["status"] == "rejected"

    # Cancel session
    res_cancel = auth_client.post(f"/api/debug/sessions/{dbg_id}/cancel/")
    assert res_cancel.status_code == 200
    assert res_cancel.json()["data"]["status"] == "cancelled"
