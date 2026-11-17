"""Unit and integration tests for Phase 10: Tauri Desktop Agent & Workspace Synchronization."""

from __future__ import annotations

import os
import shutil
import tempfile
import pytest
from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APIClient

from ai_engine.code_generation.workspace_manager import WorkspaceManager
from apps.projects.models import Project, ProjectFile

User = get_user_model()
pytestmark = pytest.mark.django_db


@pytest.fixture
def test_user():
    return User.objects.create_user(
        username="desktop_dev@devforge.ai",
        email="desktop_dev@devforge.ai",
        password="ValidPassword123!",
    )


@pytest.fixture
def other_user():
    return User.objects.create_user(
        username="other_dev@devforge.ai",
        email="other_dev@devforge.ai",
        password="ValidPassword123!",
    )


@pytest.fixture
def client_authenticated(test_user):
    client = APIClient()
    client.force_authenticate(user=test_user)
    return client


@pytest.fixture
def other_client(other_user):
    client = APIClient()
    client.force_authenticate(user=other_user)
    return client


@pytest.fixture
def temp_project(test_user):
    temp_dir = tempfile.mkdtemp(prefix="devforge_desktop_test_")
    project = Project.objects.create(
        name="Desktop Workspace Sync Test",
        description="Testing Phase 10 workspace sync",
        owner=test_user,
    )
    wm = WorkspaceManager(str(project.id))
    os.makedirs(wm.project_root, exist_ok=True)

    yield project

    # Cleanup
    if os.path.exists(wm.project_root):
        shutil.rmtree(wm.project_root, ignore_errors=True)
    if os.path.exists(temp_dir):
        shutil.rmtree(temp_dir, ignore_errors=True)


# ---------------------------------------------------------------------------
# 1. Sync Preview Endpoint Tests
# ---------------------------------------------------------------------------

def test_sync_preview_up_to_date_and_upload(temp_project, client_authenticated):
    wm = WorkspaceManager(str(temp_project.id))
    wm.write_file("main.py", "print('hello server')\n")

    import hashlib
    content = wm.read_file("main.py")
    server_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()

    local_files = [
        {
            "path": "main.py",
            "size_bytes": len(content),
            "sha256_hash": server_hash,
            "modified_at": "2026-11-17T00:00:00Z",
        },
        {
            "path": "local_new.txt",
            "size_bytes": 50,
            "sha256_hash": "local_hash_12345",
            "modified_at": "2026-11-17T01:00:00Z",
        },
    ]

    res = client_authenticated.post(
        f"/api/workspace/{temp_project.id}/sync/preview/",
        {"local_files": local_files, "base_hashes": {}},
        format="json",
    )
    assert res.status_code == status.HTTP_200_OK
    data = res.data["data"]

    assert data["up_to_date_count"] == 1
    assert data["to_upload_count"] == 1
    assert data["conflicts_count"] == 0


def test_sync_preview_detects_conflict(temp_project, client_authenticated):
    wm = WorkspaceManager(str(temp_project.id))
    wm.write_file("app.py", "server code v2\n")

    local_files = [
        {
            "path": "app.py",
            "size_bytes": 100,
            "sha256_hash": "local_modified_hash_999",
            "modified_at": "2026-11-17T02:00:00Z",
        }
    ]
    base_hashes = {"app.py": "original_baseline_hash_000"}

    res = client_authenticated.post(
        f"/api/workspace/{temp_project.id}/sync/preview/",
        {"local_files": local_files, "base_hashes": base_hashes},
        format="json",
    )
    assert res.status_code == status.HTTP_200_OK
    data = res.data["data"]

    assert data["conflicts_count"] == 1
    assert data["items"][0]["action"] == "conflict"


# ---------------------------------------------------------------------------
# 2. Sync Apply Endpoint (Push & Pull) Tests
# ---------------------------------------------------------------------------

def test_sync_apply_push_creates_checkpoint_and_saves_files(temp_project, client_authenticated):
    wm = WorkspaceManager(str(temp_project.id))

    files_to_push = [
        {"path": "index.js", "content": "console.log('pushed from desktop');\n"},
        {"path": "docs/readme.txt", "content": "Desktop synchronized documentation.\n"},
    ]

    res = client_authenticated.post(
        f"/api/workspace/{temp_project.id}/sync/apply/",
        {"direction": "push", "files": files_to_push},
        format="json",
    )
    assert res.status_code == status.HTTP_200_OK
    data = res.data["data"]

    assert data["applied_count"] == 2
    assert data["direction"] == "push"

    # Verify workspace files written
    assert "pushed from desktop" in wm.read_file("index.js")
    assert "Desktop synchronized" in wm.read_file("docs/readme.txt")

    # Verify ProjectFile records created in database
    assert ProjectFile.objects.filter(project=temp_project, path="index.js").exists()


def test_sync_apply_pull_returns_server_files(temp_project, client_authenticated):
    wm = WorkspaceManager(str(temp_project.id))
    wm.write_file("server_module.py", "# server generated content\n")

    res = client_authenticated.post(
        f"/api/workspace/{temp_project.id}/sync/apply/",
        {"direction": "pull"},
        format="json",
    )
    assert res.status_code == status.HTTP_200_OK
    data = res.data["data"]

    assert data["direction"] == "pull"
    assert data["applied_count"] >= 1
    pulled_paths = [f["path"] for f in data["files"]]
    assert "server_module.py" in pulled_paths


# ---------------------------------------------------------------------------
# 3. Multi-Tenant Cross-User Isolation
# ---------------------------------------------------------------------------

def test_sync_endpoints_block_cross_user_access(temp_project, other_client):
    res = other_client.post(
        f"/api/workspace/{temp_project.id}/sync/preview/",
        {"local_files": []},
        format="json",
    )
    assert res.status_code == status.HTTP_404_NOT_FOUND

    res = other_client.post(
        f"/api/workspace/{temp_project.id}/sync/apply/",
        {"direction": "push", "files": []},
        format="json",
    )
    assert res.status_code == status.HTTP_404_NOT_FOUND


# ---------------------------------------------------------------------------
# 4. Health Check Returns Phase 10
# ---------------------------------------------------------------------------

def test_health_check_view_reports_phase_10(client_authenticated):
    res = client_authenticated.get("/api/health/")
    assert res.status_code == status.HTTP_200_OK
    assert res.data["data"]["phase"] >= 10
    assert res.data["data"]["service"] == "devforge-ai-backend"

