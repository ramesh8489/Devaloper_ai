"""Comprehensive test suite for DevForge AI Phase 8: Git Integration, Checkpoints & Safe Rollback."""

import os
import shutil
import tempfile
import uuid
from pathlib import Path

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from rest_framework import status

from ai_engine.code_generation.workspace_manager import WorkspaceManager
from ai_engine.vcs import (
    CheckpointInfo,
    CheckpointTrigger,
    DirtyWorkingTreeError,
    GitCLI,
    GitRepoStatus,
    GitService,
    GitUnsafeCommandError,
    InvalidCheckpointError,
)
from apps.projects.models import Project, ProjectFile
from apps.vcs_hub.models import GitCheckpoint, GitOperation, GitRepository
from apps.vcs_hub.services import (
    approve_and_apply_rollback,
    create_project_checkpoint,
    ensure_git_repository,
    get_commit_history,
    get_file_diff,
    get_repository_status,
    preview_project_rollback,
)

User = get_user_model()


@pytest.fixture
def temp_repo_dir():
    """Provides an isolated temporary directory for Git tests."""
    temp_dir = tempfile.mkdtemp(prefix="devforge_git_test_")
    yield Path(temp_dir)
    shutil.rmtree(temp_dir, ignore_errors=True)


@pytest.fixture
def git_service():
    return GitService()


@pytest.fixture
def auth_user(db):
    user = User.objects.create_user(
        username="phase8_user",
        email="phase8@devforge.ai",
        password="ValidPassword123!",
    )
    return user


@pytest.fixture
def other_user(db):
    user = User.objects.create_user(
        username="other_vcs_user",
        email="other_vcs@devforge.ai",
        password="ValidPassword123!",
    )
    return user


@pytest.fixture
def project(db, auth_user, temp_repo_dir):
    p = Project.objects.create(
        owner=auth_user,
        name="Phase 8 Test Project",
        slug="phase-8-test-project",
        description="VCS Testing Project",
    )
    # Set workspace directory to temp_repo_dir
    wm = WorkspaceManager(project_id=str(p.id))
    # Pre-populate a simple file
    wm.write_file("app.py", "print('initial version')\n")
    return p


@pytest.fixture
def api_client(auth_user):
    client = Client()
    # Force login
    client.force_login(auth_user)
    return client


# =========================================================================
# 1. Low-level GitCLI & Injection Prevention Tests
# =========================================================================

def test_git_cli_blocks_dangerous_commands(temp_repo_dir):
    """Ensures forbidden commands such as push and dangerous flags are blocked."""
    cli = GitCLI()
    with pytest.raises(GitUnsafeCommandError, match="forbidden by security policy"):
        cli.run(["push", "origin", "main"], cwd=temp_repo_dir)

    with pytest.raises(GitUnsafeCommandError, match="forbidden flags"):
        cli.run(["status", "--exec=calc.exe"], cwd=temp_repo_dir)


def test_git_cli_executes_safely(temp_repo_dir):
    """Verifies standard structured git execution without shell."""
    cli = GitCLI()
    res = cli.run(["init"], cwd=temp_repo_dir)
    assert res.returncode == 0
    assert (temp_repo_dir / ".git").exists()


# =========================================================================
# 2. GitService Lifecycle, Ignores & Commit History Tests
# =========================================================================

def test_git_init_installs_default_gitignore_and_initial_commit(temp_repo_dir, git_service):
    """Verifies repository initialization, .gitignore creation, and initial commit."""
    (temp_repo_dir / "main.py").write_text("print('hello')", encoding="utf-8")
    status = git_service.init_repository(temp_repo_dir)

    assert status.is_git_repo is True
    assert status.total_commits >= 1
    assert status.branch == "main"
    assert (temp_repo_dir / ".gitignore").exists()

    gitignore_content = (temp_repo_dir / ".gitignore").read_text(encoding="utf-8")
    assert ".env" in gitignore_content
    assert "*secret*" in gitignore_content
    assert "node_modules/" in gitignore_content


def test_git_service_excludes_protected_secrets(temp_repo_dir, git_service):
    """Verifies that .env and secret files are not tracked or committed."""
    git_service.init_repository(temp_repo_dir)

    # Create a secret file and a regular file
    (temp_repo_dir / ".env").write_text("SECRET_KEY=supersecret123", encoding="utf-8")
    (temp_repo_dir / "secret.key").write_text("private_key_data", encoding="utf-8")
    (temp_repo_dir / "index.js").write_text("console.log('hi');", encoding="utf-8")

    status = git_service.get_status(temp_repo_dir)
    # .env and secret.key must be completely ignored by git
    assert ".env" not in status.untracked_files
    assert ".env" not in status.staged_files
    assert "secret.key" not in status.untracked_files
    assert "index.js" in status.untracked_files


def test_git_service_status_clean_and_dirty(temp_repo_dir, git_service):
    """Tests clean working tree vs unstaged/untracked modifications."""
    git_service.init_repository(temp_repo_dir)
    status_initial = git_service.get_status(temp_repo_dir)
    assert status_initial.is_clean is True

    # Add new file
    (temp_repo_dir / "feature.py").write_text("def run(): pass\n", encoding="utf-8")
    status_untracked = git_service.get_status(temp_repo_dir)
    assert status_untracked.is_clean is False
    assert "feature.py" in status_untracked.untracked_files


def test_git_service_commit_history_and_diff(temp_repo_dir, git_service):
    """Tests commit history retrieval and structured diff generation."""
    git_service.init_repository(temp_repo_dir)

    # Modify and commit
    (temp_repo_dir / "calc.py").write_text("def add(a, b): return a + b\n", encoding="utf-8")
    cp = git_service.create_checkpoint(
        temp_repo_dir,
        project_id="p1",
        trigger_reason=CheckpointTrigger.MANUAL,
        message="Add calculator module",
        user_id="u1",
    )
    assert cp.commit_hash != ""

    history = git_service.get_commit_history(temp_repo_dir)
    assert len(history) >= 2
    assert any("Add calculator module" in c.message for c in history)

    # Make second modification to calc.py
    (temp_repo_dir / "calc.py").write_text("def add(a, b): return a + b\ndef sub(a, b): return a - b\n", encoding="utf-8")
    diffs = git_service.get_diff(temp_repo_dir, file_path="calc.py")
    assert len(diffs) == 1
    assert diffs[0].file_path == "calc.py"
    assert diffs[0].additions > 0


# =========================================================================
# 3. Checkpoint System & Safe Rollback Engine Tests
# =========================================================================

def test_checkpoint_creation_triggers(temp_repo_dir, git_service):
    """Verifies checkpoint creation under various triggers (manual, pre_codegen, pre_repair)."""
    git_service.init_repository(temp_repo_dir)

    cp_manual = git_service.create_checkpoint(
        temp_repo_dir,
        project_id="test-p",
        trigger_reason=CheckpointTrigger.MANUAL,
        message="User snapshot before experiment",
        user_id="user-1",
    )
    assert cp_manual.trigger_reason == CheckpointTrigger.MANUAL
    assert cp_manual.tag_name.startswith("checkpoint-")

    (temp_repo_dir / "code.py").write_text("v1 = 1", encoding="utf-8")
    cp_codegen = git_service.create_checkpoint(
        temp_repo_dir,
        project_id="test-p",
        trigger_reason=CheckpointTrigger.PRE_CODEGEN,
        message="Pre-codegen checkpoint for session 123",
        user_id="user-1",
        associated_id="session-123",
    )
    assert cp_codegen.trigger_reason == CheckpointTrigger.PRE_CODEGEN
    assert cp_codegen.associated_id == "session-123"


def test_rollback_preview_and_dirty_tree_protection(temp_repo_dir, git_service):
    """Verifies that rollback preview detects changes and protects dirty working trees."""
    git_service.init_repository(temp_repo_dir)

    # Checkpoint 1
    (temp_repo_dir / "file.txt").write_text("version 1\n", encoding="utf-8")
    cp1 = git_service.create_checkpoint(
        temp_repo_dir,
        project_id="p1",
        trigger_reason=CheckpointTrigger.MANUAL,
        message="Checkpoint 1",
        user_id="u1",
    )

    # Checkpoint 2
    (temp_repo_dir / "file.txt").write_text("version 2\n", encoding="utf-8")
    cp2 = git_service.create_checkpoint(
        temp_repo_dir,
        project_id="p1",
        trigger_reason=CheckpointTrigger.MANUAL,
        message="Checkpoint 2",
        user_id="u1",
    )

    # Preview rollback from cp2 to cp1 (clean tree)
    preview = git_service.preview_rollback(
        temp_repo_dir,
        target_commit=cp1.commit_hash,
        target_checkpoint_id=cp1.checkpoint_id,
    )
    assert preview.safe_to_rollback is True
    assert "file.txt" in preview.affected_files
    assert preview.has_uncommitted_changes is False

    # Now make uncommitted edit
    (temp_repo_dir / "file.txt").write_text("dirty uncommitted\n", encoding="utf-8")
    preview_dirty = git_service.preview_rollback(
        temp_repo_dir,
        target_commit=cp1.commit_hash,
        target_checkpoint_id=cp1.checkpoint_id,
    )
    assert preview_dirty.safe_to_rollback is False
    assert preview_dirty.has_uncommitted_changes is True
    assert "uncommitted modifications" in preview_dirty.warning_message


def test_safe_rollback_execution_and_reversibility(temp_repo_dir, git_service):
    """
    Tests complete safe rollback:
    1. Reverts file contents accurately.
    2. Automatically creates pre_rollback safety checkpoint.
    3. Preserves commit lineage additively (no lost commits).
    """
    git_service.init_repository(temp_repo_dir)

    # Step 1: Create original file
    file_path = temp_repo_dir / "script.py"
    file_path.write_text("print('stable version 1.0')\n", encoding="utf-8")
    cp1 = git_service.create_checkpoint(
        temp_repo_dir,
        project_id="p1",
        trigger_reason=CheckpointTrigger.MANUAL,
        message="Stable v1.0",
        user_id="u1",
    )

    # Step 2: Make faulty modification
    file_path.write_text("print('broken version 2.0')\nraise RuntimeError()\n", encoding="utf-8")
    cp2 = git_service.create_checkpoint(
        temp_repo_dir,
        project_id="p1",
        trigger_reason=CheckpointTrigger.MANUAL,
        message="Broken v2.0",
        user_id="u1",
    )
    assert "broken" in file_path.read_text(encoding="utf-8")

    # Step 3: Execute safe rollback to cp1
    result = git_service.safe_rollback(
        temp_repo_dir,
        project_id="p1",
        target_commit=cp1.commit_hash,
        user_id="u1",
        target_checkpoint_id=cp1.checkpoint_id,
    )
    assert result.success is True
    assert result.safety_checkpoint_id != ""

    # Step 4: Verify disk content is restored to v1.0
    restored_content = file_path.read_text(encoding="utf-8")
    assert "stable version 1.0" in restored_content
    assert "broken" not in restored_content

    # Step 5: Verify history is preserved additively
    history = git_service.get_commit_history(temp_repo_dir)
    # The history contains cp1, cp2, pre_rollback safety checkpoint, and rollback commit!
    assert len(history) >= 4
    assert any("DevForge Rollback" in c.message for c in history)


# =========================================================================
# 4. Backend Service Layer & Database Integration Tests
# =========================================================================

def test_service_ensure_git_repository(db, project, auth_user):
    """Tests ensure_git_repository service and database entity creation."""
    repo = ensure_git_repository(project, auth_user)
    assert repo.is_initialized is True
    assert repo.default_branch == "main"
    assert GitOperation.objects.filter(project=project, operation_type=GitOperation.OperationType.INIT).exists()


def test_service_create_checkpoint_and_audit(db, project, auth_user):
    """Tests create_project_checkpoint service, database records, and audit."""
    cp = create_project_checkpoint(
        project=project,
        user=auth_user,
        trigger_reason="manual",
        message="Test checkpoint via service",
    )
    assert cp.commit_hash != ""
    assert cp.trigger_reason == "manual"
    assert GitCheckpoint.objects.filter(id=cp.id).exists()
    assert GitOperation.objects.filter(project=project, operation_type=GitOperation.OperationType.CHECKPOINT).exists()


def test_service_rollback_synchronizes_project_files(db, project, auth_user):
    """Tests that approve_and_apply_rollback updates ProjectFile database records."""
    ensure_git_repository(project, auth_user)

    wm = WorkspaceManager(project_id=str(project.id))
    wm.write_file("main.py", "version_1 = True\n")
    cp1 = create_project_checkpoint(project, auth_user, "manual", "State 1")

    wm.write_file("main.py", "version_2 = True\n")
    wm.write_file("temp_extra.py", "extra = True\n")
    cp2 = create_project_checkpoint(project, auth_user, "manual", "State 2")

    # Sync ProjectFiles for cp2
    ProjectFile.objects.update_or_create(project=project, path="main.py", defaults={"content": "version_2 = True\n"})
    ProjectFile.objects.update_or_create(project=project, path="temp_extra.py", defaults={"content": "extra = True\n"})

    # Rollback to cp1
    res = approve_and_apply_rollback(
        project=project,
        user=auth_user,
        checkpoint_id=str(cp1.id),
        confirmation_text="CONFIRM",
    )
    assert res["success"] is True

    # Verify main.py on disk and in database
    assert "version_1" in wm.read_file("main.py")
    db_file = ProjectFile.objects.get(project=project, path="main.py")
    assert "version_1" in db_file.content

    # temp_extra.py should be removed
    assert not ProjectFile.objects.filter(project=project, path="temp_extra.py").exists()


# =========================================================================
# 5. REST API Security & Multi-Tenant Tests
# =========================================================================

def test_api_status_and_commits(api_client, project):
    """Tests GET /api/vcs/<project_id>/status/ and /commits/."""
    # Status
    res = api_client.get(f"/api/vcs/{project.id}/status/")
    assert res.status_code == status.HTTP_200_OK
    data = res.json()["data"]
    assert data["is_git_repo"] is True
    assert "branch" in data

    # Commits
    res_commits = api_client.get(f"/api/vcs/{project.id}/commits/")
    assert res_commits.status_code == status.HTTP_200_OK
    assert isinstance(res_commits.json()["data"], list)


def test_api_checkpoint_create_and_list(api_client, project):
    """Tests creating and listing checkpoints via REST API."""
    # Create
    create_res = api_client.post(
        f"/api/vcs/{project.id}/checkpoints/",
        data={"message": "REST API Milestone 1", "trigger_reason": "manual"},
        content_type="application/json",
    )
    assert create_res.status_code == status.HTTP_201_CREATED
    cp_data = create_res.json()["data"]
    assert cp_data["message"] == "REST API Milestone 1"

    # List
    list_res = api_client.get(f"/api/vcs/{project.id}/checkpoints/")
    assert list_res.status_code == status.HTTP_200_OK
    checkpoints = list_res.json()["data"]
    assert len(checkpoints) >= 1
    assert any(c["id"] == cp_data["id"] for c in checkpoints)


def test_api_rollback_preview_and_apply_flow(api_client, project, auth_user):
    """Tests rollback preview and confirmation apply via REST API."""
    ensure_git_repository(project, auth_user)
    cp = create_project_checkpoint(project, auth_user, "manual", "Initial state for rollback")

    # Make modification
    wm = WorkspaceManager(project_id=str(project.id))
    wm.write_file("new_feature.py", "# new code\n")
    create_project_checkpoint(project, auth_user, "manual", "Added new feature")

    # 1. Preview
    preview_res = api_client.post(
        f"/api/vcs/{project.id}/rollback/preview/",
        data={"checkpoint_id": str(cp.id)},
        content_type="application/json",
    )
    assert preview_res.status_code == status.HTTP_200_OK
    preview_data = preview_res.json()["data"]
    assert "new_feature.py" in preview_data["affected_files"]
    assert preview_data["safe_to_rollback"] is True

    # 2. Apply without CONFIRM (should fail)
    bad_apply_res = api_client.post(
        f"/api/vcs/{project.id}/rollback/apply/",
        data={"checkpoint_id": str(cp.id), "confirmation": "maybe"},
        content_type="application/json",
    )
    assert bad_apply_res.status_code == status.HTTP_400_BAD_REQUEST

    # 3. Apply with CONFIRM
    apply_res = api_client.post(
        f"/api/vcs/{project.id}/rollback/apply/",
        data={"checkpoint_id": str(cp.id), "confirmation": "CONFIRM"},
        content_type="application/json",
    )
    assert apply_res.status_code == status.HTTP_200_OK
    assert apply_res.json()["data"]["success"] is True


def test_api_cross_project_isolation(db, project, other_user):
    """Verifies that an unauthorized user cannot access another project's VCS endpoints."""
    other_client = Client()
    other_client.force_login(other_user)

    # Attempt to view status
    res = other_client.get(f"/api/vcs/{project.id}/status/")
    assert res.status_code in (status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND)

    # Attempt to create checkpoint
    res_cp = other_client.post(
        f"/api/vcs/{project.id}/checkpoints/",
        data={"message": "Unauthorized checkpoint"},
        content_type="application/json",
    )
    assert res_cp.status_code in (status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND)

