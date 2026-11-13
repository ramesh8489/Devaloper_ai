"""Phase 4 Automated Verification Suite: Autonomous Code Generation & Workspace Management.

Covers all 24 required verification scenarios:
1. Generate valid file manifest.
2. Reject duplicate file paths.
3. Reject absolute paths.
4. Reject path traversal (..).
5. Reject symlink workspace escape.
6. Generate valid Python source code.
7. Generate valid TypeScript source code.
8. Modify existing file without losing unrelated content.
9. Preserve original files before approval.
10. Reject application without approval.
11. Apply approved file generation.
12. Reject stale file hashes.
13. Reject changed content after approval.
14. Enforce project ownership.
15. Enforce workspace root boundaries.
16. Prevent duplicate application.
17. Handle cancellation.
18. Handle partial application failure with compensation.
19. Preserve recovery information.
20. Respect LOCAL_ONLY mode.
21. Prevent silent cloud fallback.
22. Reject unsupported file extensions.
23. Prevent secret-file modification without approval.
24. Verify generation history.
"""

from __future__ import annotations

import os
import tempfile
import uuid
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from ai_engine.code_generation import (
    ApprovalDecision,
    ApprovalRecord,
    ApprovalRequiredError,
    DiffEngine,
    DuplicatePathError,
    FileApplicationError,
    FileManifest,
    FileOperation,
    FilePlanEntry,
    FileSizeLimitExceededError,
    FileValidator,
    GeneratedFileResult,
    GenerationContext,
    GenerationEngine,
    PathTraversalError,
    SecretFileProtectedError,
    StaleFileHashError,
    UnsupportedFileTypeError,
    WorkspaceBoundaryError,
    WorkspaceManager,
)
from ai_engine.code_generation.code_generator import CodeGenerator
from ai_engine.code_generation.file_planner import FilePlanner
from ai_engine.code_generation.patch_applier import PatchApplier
from ai_engine.code_generation.workspace_manager import compute_sha256
from ai_engine.providers.base import (
    AIExecutionMode,
    CloudConsentRequiredError,
    GenerationRequest,
    GenerationResponse,
    ProviderConfig,
    ProviderNotConfiguredError,
    ProviderType,
)
from ai_engine.router.model_router import ModelRouter, RouteCandidate
from apps.accounts.models import User
from apps.ai_hub.models import (
    AgentTask,
    CodeGenerationSession,
    FileChangeApproval,
    GeneratedFileRecord,
    OrchestrationWorkflow,
    WorkspaceOperationAudit,
)
from apps.projects.models import Project, ProjectFile


@pytest.fixture
def temp_workspace():
    """Provides a fresh isolated temporary directory as DEVFORGE_WORKSPACE_ROOT."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def auth_user():
    user = User.objects.create_user(
        username=f"coder_{uuid.uuid4().hex[:6]}",
        email="coder@example.com",
        password="ValidPassword123!",
    )
    return user


@pytest.fixture
def auth_client(auth_user):
    client = APIClient()
    client.force_authenticate(user=auth_user)
    return client


@pytest.fixture
def sample_project(auth_user):
    return Project.objects.create(
        owner=auth_user,
        name="DevForge Core",
        slug=f"devforge-core-{uuid.uuid4().hex[:4]}",
        description="Autonomous developer platform",
    )


# =============================================================================
# SCENARIOS 1-5: FILE PLANNING & PATH SECURITY
# =============================================================================


def test_scenario_1_generate_valid_file_manifest(temp_workspace):
    """Scenario 1: Generate valid file manifest."""
    ws = WorkspaceManager("proj-1", workspace_root=temp_workspace)
    planner = FilePlanner(ws)

    ctx = GenerationContext(
        project_id="proj-1",
        project_name="ShopApp",
        task_title="Build Order Service",
        task_instructions="Create order processing service",
    )
    manifest = planner.plan_files(ctx)
    assert isinstance(manifest, FileManifest)
    assert len(manifest.files) >= 1
    assert all(isinstance(f, FilePlanEntry) for f in manifest.files)
    assert manifest.total_files == len(manifest.files)


def test_scenario_2_reject_duplicate_file_paths(temp_workspace):
    """Scenario 2: Reject duplicate file paths in a single manifest."""
    ws = WorkspaceManager("proj-1", workspace_root=temp_workspace)
    planner = FilePlanner(ws)

    # Mock fallback to return duplicate paths
    with patch.object(
        planner,
        "_generate_fallback_plan",
        return_value=[
            {"path": "backend/models.py", "operation": "create", "language": "python"},
            {"path": "backend/models.py", "operation": "modify", "language": "python"},
        ],
    ):
        ctx = GenerationContext(project_id="proj-1", project_name="Test", task_title="Models")
        with pytest.raises(DuplicatePathError):
            planner.plan_files(ctx)


def test_scenario_3_reject_absolute_paths(temp_workspace):
    """Scenario 3: Reject absolute paths."""
    ws = WorkspaceManager("proj-1", workspace_root=temp_workspace)
    with pytest.raises(PathTraversalError):
        ws.sanitize_and_resolve_path("C:/Windows/System32/calc.exe")
    with pytest.raises(PathTraversalError):
        ws.sanitize_and_resolve_path("/etc/passwd")


def test_scenario_4_reject_path_traversal(temp_workspace):
    """Scenario 4: Reject path traversal ('..')."""
    ws = WorkspaceManager("proj-1", workspace_root=temp_workspace)
    with pytest.raises(PathTraversalError):
        ws.sanitize_and_resolve_path("../escape.py")
    with pytest.raises(PathTraversalError):
        ws.sanitize_and_resolve_path("sub/../../escape.py")


def test_scenario_5_reject_symlink_workspace_escape(temp_workspace):
    """Scenario 5: Reject symlink workspace escape."""
    ws = WorkspaceManager("proj-1", workspace_root=temp_workspace)
    outside_dir = temp_workspace / "outside_dir"
    outside_dir.mkdir(parents=True, exist_ok=True)
    secret_target = outside_dir / "secret.txt"
    secret_target.write_text("classified", encoding="utf-8")

    # Create symlink pointing outside
    symlink_path = ws.project_dir / "symlink_test"
    try:
        os.symlink(outside_dir, symlink_path, target_is_directory=True)
        with pytest.raises(PathTraversalError):
            ws.sanitize_and_resolve_path("symlink_test/secret.txt")
    except (OSError, NotImplementedError):
        # On Windows without developer mode/privilege, symlink creation might fail
        pass


# =============================================================================
# SCENARIOS 6-8: CODE GENERATION & SAFE MODIFICATION
# =============================================================================


def test_scenario_6_generate_valid_python_source_code():
    """Scenario 6: Generate valid Python source code."""
    generator = CodeGenerator()
    entry = FilePlanEntry(
        path="backend/services/user_service.py",
        operation=FileOperation.CREATE,
        language="python",
        purpose="User management business service",
    )
    ctx = GenerationContext(project_id="proj-1", project_name="App", task_title="User Service")
    code, is_valid, errors = generator.generate_file_content(entry, ctx)
    assert is_valid is True
    assert len(errors) == 0
    # Static AST parse check
    valid_ast, ast_errs = FileValidator.validate_content(entry.path, code, "python")
    assert valid_ast is True


def test_scenario_7_generate_valid_typescript_source_code():
    """Scenario 7: Generate valid TypeScript source code."""
    generator = CodeGenerator()
    entry = FilePlanEntry(
        path="frontend/src/components/UserProfile.tsx",
        operation=FileOperation.CREATE,
        language="typescript",
        purpose="User profile React component",
    )
    ctx = GenerationContext(project_id="proj-1", project_name="App", task_title="User Profile")
    code, is_valid, errors = generator.generate_file_content(entry, ctx)
    assert is_valid is True
    assert len(errors) == 0
    assert "Component" in code or "export" in code


def test_scenario_8_modify_existing_file_without_losing_unrelated_content():
    """Scenario 8: Modify existing file without losing unrelated content."""
    original = (
        '"""Core models."""\n\n'
        "class LegacyEntity:\n"
        "    def original_business_logic(self):\n"
        "        return 'important_legacy_value'\n"
    )
    generator = CodeGenerator()
    entry = FilePlanEntry(
        path="backend/models.py",
        operation=FileOperation.MODIFY,
        language="python",
        purpose="Add audit log function",
    )
    ctx = GenerationContext(project_id="proj-1", project_name="App", task_title="Models")
    updated, is_valid, errors = generator.generate_file_content(entry, ctx, existing_content=original)
    assert is_valid is True
    assert "LegacyEntity" in updated
    assert "original_business_logic" in updated
    assert "important_legacy_value" in updated


# =============================================================================
# SCENARIOS 9-13: STAGING, DIFFS, APPROVAL & HASH VERIFICATION
# =============================================================================


def test_scenario_9_preserve_original_files_before_approval(temp_workspace):
    """Scenario 9: Preserve original files before approval (staged separately)."""
    ws = WorkspaceManager("proj-1", workspace_root=temp_workspace)
    orig_path = "backend/service.py"
    orig_content = "def existing_fn():\n    return 42\n"
    ws.write_file_atomic(orig_path, orig_content)

    engine = GenerationEngine(ws)
    manifest = FileManifest(
        manifest_id="m1",
        project_id="proj-1",
        files=[
            FilePlanEntry(
                path=orig_path,
                operation=FileOperation.MODIFY,
                language="python",
                purpose="Update service",
            )
        ],
    )
    ctx = GenerationContext(project_id="proj-1", project_name="App", task_title="Task")
    staged = engine.generate_and_stage_files(manifest, ctx, "gen-123")

    # Assert active workspace file is UNCHANGED before approval
    assert ws.read_file(orig_path) == orig_content

    # Staged file exists in .devforge/staging/gen-123/
    staging_file = ws.project_dir / ".devforge" / "staging" / "gen-123" / "backend" / "service.py"
    assert staging_file.exists()


def test_scenario_10_reject_application_without_approval(temp_workspace):
    """Scenario 10: Reject application without approval."""
    ws = WorkspaceManager("proj-1", workspace_root=temp_workspace)
    applier = PatchApplier(ws)

    approval = ApprovalRecord(
        generation_id="gen-1",
        approved_by="user-1",
        approved_at="2026-01-01T00:00:00Z",
        decision=ApprovalDecision.REJECTED,
        file_hashes={"backend/app.py": "abc"},
    )
    staged = [
        GeneratedFileResult(
            path="backend/app.py",
            operation=FileOperation.CREATE,
            language="python",
            content="print(1)",
            generated_hash="abc",
        )
    ]
    with pytest.raises(ApprovalRequiredError):
        applier.apply_approved_generation(approval, staged)


def test_scenario_11_apply_approved_file_generation(temp_workspace):
    """Scenario 11: Apply approved file generation."""
    ws = WorkspaceManager("proj-1", workspace_root=temp_workspace)
    applier = PatchApplier(ws)

    code = "def new_feature():\n    return True\n"
    code_hash = compute_sha256(code)
    staged = [
        GeneratedFileResult(
            path="backend/feature.py",
            operation=FileOperation.CREATE,
            language="python",
            content=code,
            original_content="",
            original_hash="",
            generated_hash=code_hash,
        )
    ]
    approval = ApprovalRecord(
        generation_id="gen-1",
        approved_by="user-1",
        approved_at="2026-01-01T00:00:00Z",
        decision=ApprovalDecision.APPROVED,
        file_hashes={"backend/feature.py": code_hash},
    )

    result = applier.apply_approved_generation(approval, staged)
    assert "backend/feature.py" in result.applied_files
    assert ws.read_file("backend/feature.py") == code


def test_scenario_12_reject_stale_file_hashes(temp_workspace):
    """Scenario 12: Reject application if target file was modified on disk after review."""
    ws = WorkspaceManager("proj-1", workspace_root=temp_workspace)
    target_path = "backend/models.py"
    orig_code = "class A: pass\n"
    ws.write_file_atomic(target_path, orig_code)
    orig_hash = compute_sha256(orig_code)

    staged = [
        GeneratedFileResult(
            path=target_path,
            operation=FileOperation.MODIFY,
            language="python",
            content="class A:\n    added = 1\n",
            original_content=orig_code,
            original_hash=orig_hash,
            generated_hash=compute_sha256("class A:\n    added = 1\n"),
        )
    ]
    approval = ApprovalRecord(
        generation_id="gen-1",
        approved_by="user-1",
        approved_at="2026-01-01T00:00:00Z",
        decision=ApprovalDecision.APPROVED,
        file_hashes={target_path: staged[0].generated_hash},
    )

    # Simulate another edit on disk before approval application
    ws.write_file_atomic(target_path, "class A:\n    concurrent_edit = True\n")

    applier = PatchApplier(ws)
    with pytest.raises(StaleFileHashError):
        applier.apply_approved_generation(approval, staged)


def test_scenario_13_reject_changed_content_after_approval(temp_workspace):
    """Scenario 13: Reject changed content after approval."""
    ws = WorkspaceManager("proj-1", workspace_root=temp_workspace)
    applier = PatchApplier(ws)

    staged = [
        GeneratedFileResult(
            path="backend/app.py",
            operation=FileOperation.CREATE,
            language="python",
            content="malicious_injection = True",
            generated_hash=compute_sha256("malicious_injection = True"),
        )
    ]
    approval = ApprovalRecord(
        generation_id="gen-1",
        approved_by="user-1",
        approved_at="2026-01-01T00:00:00Z",
        decision=ApprovalDecision.APPROVED,
        file_hashes={"backend/app.py": "previously_approved_hash_different"},
    )
    with pytest.raises(ApprovalRequiredError):
        applier.apply_approved_generation(approval, staged)


# =============================================================================
# SCENARIOS 14-16: SECURITY BOUNDARIES & IDEMPOTENCY
# =============================================================================


@pytest.mark.django_db
def test_scenario_14_enforce_project_ownership(auth_client):
    """Scenario 14: Enforce project ownership."""
    other_user = User.objects.create_user(
        username=f"other_{uuid.uuid4().hex[:6]}",
        email="other@example.com",
        password="ValidPassword123!",
    )
    other_project = Project.objects.create(
        owner=other_user,
        name="Other Project",
        slug="other-proj",
    )
    # Attempt to create codegen session on other user's project
    resp = auth_client.post(
        "/api/codegen/sessions/",
        {"project_id": str(other_project.id)},
        format="json",
    )
    assert resp.status_code == status.HTTP_404_NOT_FOUND


def test_scenario_15_enforce_workspace_root_boundaries(temp_workspace):
    """Scenario 15: Enforce workspace root boundaries."""
    ws = WorkspaceManager("proj-1", workspace_root=temp_workspace)
    with pytest.raises(PathTraversalError):
        ws.write_file_atomic("../outside.py", "malicious")


@pytest.mark.django_db
def test_scenario_16_prevent_duplicate_application(temp_workspace, auth_user):
    """Scenario 16: Prevent duplicate application of already applied generation."""
    project = Project.objects.create(owner=auth_user, name="Dup Test", slug="dup-test")
    session = CodeGenerationSession.objects.create(
        owner=auth_user,
        project=project,
        status=CodeGenerationSession.Status.APPLIED,
    )
    FileChangeApproval.objects.create(
        session=session,
        decision="approved",
        approved_by=auth_user,
        approved_hashes={"file.py": "hash"},
    )
    from apps.ai_hub.codegen_services import apply_session_changes

    with pytest.raises(ApprovalRequiredError):
        apply_session_changes(str(session.id), auth_user)


# =============================================================================
# SCENARIOS 17-19: CANCELLATION, COMPENSATION & RECOVERY
# =============================================================================


def test_scenario_17_handle_cancellation(temp_workspace):
    """Scenario 17: Handle cancellation cleanly."""
    ws = WorkspaceManager("proj-1", workspace_root=temp_workspace)
    engine = GenerationEngine(ws)
    manifest = FileManifest(
        manifest_id="m1",
        project_id="proj-1",
        files=[
            FilePlanEntry(path="file1.py", operation=FileOperation.CREATE, language="python"),
            FilePlanEntry(path="file2.py", operation=FileOperation.CREATE, language="python"),
        ],
    )
    ctx = GenerationContext(project_id="proj-1", project_name="App", task_title="Task")

    # Cancelled immediately
    with pytest.raises(InterruptedError):
        engine.generate_and_stage_files(manifest, ctx, "gen-cancel", is_cancelled=lambda: True)


def test_scenario_18_handle_partial_application_failure_with_compensation(temp_workspace):
    """Scenario 18: Multi-file batch fails partway through; compensation restores original files."""
    ws = WorkspaceManager("proj-1", workspace_root=temp_workspace)
    file1 = "backend/existing.py"
    file2 = "backend/broken.py"

    original_content = "def original(): pass\n"
    ws.write_file_atomic(file1, original_content)
    orig_hash = compute_sha256(original_content)

    new_file1 = "def updated(): pass\n"
    new_file1_hash = compute_sha256(new_file1)
    new_file2 = "def second(): pass\n"
    new_file2_hash = compute_sha256(new_file2)

    staged = [
        GeneratedFileResult(
            path=file1,
            operation=FileOperation.MODIFY,
            language="python",
            content=new_file1,
            original_content=original_content,
            original_hash=orig_hash,
            generated_hash=new_file1_hash,
        ),
        GeneratedFileResult(
            path=file2,
            operation=FileOperation.CREATE,
            language="python",
            content=new_file2,
            original_content="",
            original_hash="",
            generated_hash=new_file2_hash,
        ),
    ]

    approval = ApprovalRecord(
        generation_id="gen-batch",
        approved_by="user-1",
        approved_at="2026-01-01T00:00:00Z",
        decision=ApprovalDecision.APPROVED,
        file_hashes={file1: new_file1_hash, file2: new_file2_hash},
    )

    applier = PatchApplier(ws)

    # Simulate error on writing file2
    original_write = ws.write_file_atomic

    def fail_on_second(path, content):
        if path == file2:
            raise OSError("Simulated disk write failure on second file")
        return original_write(path, content)

    with patch.object(ws, "write_file_atomic", side_effect=fail_on_second):
        with pytest.raises(FileApplicationError):
            applier.apply_approved_generation(approval, staged)

    # Verification: compensation must have restored file1 back to original content!
    assert ws.read_file(file1) == original_content


def test_scenario_19_preserve_recovery_information(temp_workspace):
    """Scenario 19: Preserves diff information and line change metrics."""
    diff_res = DiffEngine.generate_diff(
        path="service.py",
        operation=FileOperation.MODIFY,
        original_content="def a(): pass\n",
        generated_content="def a(): pass\ndef b(): pass\n",
    )
    assert diff_res.added_lines_count == 1
    assert diff_res.removed_lines_count == 0
    assert "+++ b/service.py" in diff_res.unified_diff


# =============================================================================
# SCENARIOS 20-24: PRIVACY, RESTRICTIONS & HISTORY
# =============================================================================


def test_scenario_20_respect_local_only_mode():
    """Scenario 20: Respect LOCAL_ONLY mode (never routes to remote cloud)."""
    router = ModelRouter()
    cloud_config = ProviderConfig(
        name="Claude",
        provider_id="cloud-1",
        provider_type=ProviderType.CLOUD_ANTHROPIC,
        is_local=False,
    )
    candidate = RouteCandidate(provider_id="cloud-1", model_id="claude-3-5", is_local=False)

    # In LOCAL_ONLY, candidate is filtered out, raising ProviderNotConfiguredError
    with pytest.raises(ProviderNotConfiguredError):
        router._filter_candidates([candidate], mode=AIExecutionMode.LOCAL_ONLY, contains_private_code=True, cloud_consent_granted=False)


def test_scenario_21_prevent_silent_cloud_fallback():
    """Scenario 21: Prevent silent cloud fallback without consent."""
    router = ModelRouter()
    candidate = RouteCandidate(provider_id="cloud-1", model_id="gpt-4o", is_local=False)
    with pytest.raises(CloudConsentRequiredError):
        router._filter_candidates([candidate], mode=AIExecutionMode.CLOUD_ONLY, contains_private_code=True, cloud_consent_granted=False)


def test_scenario_22_reject_unsupported_file_extensions(temp_workspace):
    """Scenario 22: Reject unsupported file extensions (e.g. .exe, .sh, .bat)."""
    ws = WorkspaceManager("proj-1", workspace_root=temp_workspace)
    with pytest.raises(UnsupportedFileTypeError):
        ws.sanitize_and_resolve_path("malicious.exe")
    with pytest.raises(UnsupportedFileTypeError):
        ws.sanitize_and_resolve_path("script.sh")
    with pytest.raises(UnsupportedFileTypeError):
        ws.sanitize_and_resolve_path("script.bat")


def test_scenario_23_prevent_secret_file_modification_without_approval(temp_workspace):
    """Scenario 23: Prevent secret-file modification (.env, credentials)."""
    ws = WorkspaceManager("proj-1", workspace_root=temp_workspace)
    with pytest.raises(SecretFileProtectedError):
        ws.sanitize_and_resolve_path(".env")
    with pytest.raises(SecretFileProtectedError):
        ws.sanitize_and_resolve_path(".env.production")
    with pytest.raises(SecretFileProtectedError):
        ws.sanitize_and_resolve_path("credentials.json")


@pytest.mark.django_db
def test_scenario_24_verify_generation_history_via_api(auth_client, sample_project):
    """Scenario 24: Verify generation session history retrieval via API."""
    session1 = CodeGenerationSession.objects.create(
        owner=sample_project.owner,
        project=sample_project,
        title="Session 1",
        status=CodeGenerationSession.Status.APPLIED,
    )
    session2 = CodeGenerationSession.objects.create(
        owner=sample_project.owner,
        project=sample_project,
        title="Session 2",
        status=CodeGenerationSession.Status.READY_FOR_REVIEW,
    )

    resp = auth_client.get(f"/api/codegen/sessions/?project_id={sample_project.id}")
    assert resp.status_code == status.HTTP_200_OK
    data = resp.data["data"]
    assert len(data) >= 2
    session_ids = [s["id"] for s in data]
    assert str(session1.id) in session_ids
    assert str(session2.id) in session_ids


def test_scenario_25_live_ollama_code_generation():
    """Scenario 25 (Live Ollama Integration): Generate code with local qwen2.5-coder:1.5b on CPU."""
    from ai_engine.providers.ollama_provider import OllamaProvider

    config = ProviderConfig(
        name="Ollama Local",
        provider_id="local_ollama",
        provider_type=ProviderType.OLLAMA,
        base_url="http://localhost:11434",
        is_local=True,
    )
    provider = OllamaProvider(config)
    if not provider.health_check():
        pytest.skip("Local Ollama is not accessible at http://localhost:11434")

    router = ModelRouter(providers={"local_ollama": provider})
    generator = CodeGenerator(router=router, preferred_model_id="qwen2.5-coder:1.5b")

    entry = FilePlanEntry(
        path="backend/utils/calc.py",
        operation=FileOperation.CREATE,
        language="python",
        purpose="Simple calculator with add and multiply functions",
        expected_interfaces=["add", "multiply"],
    )
    ctx = GenerationContext(
        project_id="proj-live",
        project_name="Calculator",
        task_title="Math Utilities",
    )

    code, is_valid, errors = generator.generate_file_content(entry, ctx)
    assert len(code) > 0
    assert is_valid is True
    assert len(errors) == 0
    # AST parse
    import ast
    parsed = ast.parse(code)
    assert parsed is not None

