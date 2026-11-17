"""Phase 11 Unit and Integration Tests: Deployment Automation, Observability, and Backups."""

from __future__ import annotations

import io
import json
import shutil
from pathlib import Path
from unittest.mock import patch

import pytest
from django.conf import settings
from django.core.management import call_command
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.audit.models import AuditLog


@pytest.fixture
def auth_client():
    user = User.objects.create_user(
        username="phase11_admin",
        email="admin@devforge.ai",
        password="ValidPassword123!",
        role="admin",
    )
    client = APIClient()
    client.force_authenticate(user=user)
    return client, user


@pytest.mark.django_db
def test_health_check_reports_phase_11(auth_client):
    client, _ = auth_client
    resp = client.get("/api/health/")
    assert resp.status_code == status.HTTP_200_OK
    assert resp.data["success"] is True
    assert resp.data["data"]["phase"] == 11
    assert resp.data["data"]["status"] == "healthy"


@pytest.mark.django_db
def test_detailed_health_check_endpoint(auth_client):
    client, _ = auth_client
    resp = client.get("/api/health/detailed/")
    assert resp.status_code == status.HTTP_200_OK
    data = resp.data["data"]
    assert data["service"] == "devforge-ai-backend"
    assert data["phase"] == 11
    assert "components" in data
    components = data["components"]

    # Verify component checks
    assert "database" in components
    assert components["database"]["status"] == "healthy"
    assert "storage" in components
    assert components["storage"]["status"] in ("healthy", "warning")
    assert "docker" in components
    assert "git" in components
    assert "ai_provider" in components


@pytest.mark.django_db
def test_request_id_middleware_assigns_and_correlates(auth_client):
    client, _ = auth_client
    # 1. Unspecified request ID
    resp1 = client.get("/api/health/")
    assert "X-Request-ID" in resp1.headers
    req_id = resp1.headers["X-Request-ID"]
    assert len(req_id) > 10

    # 2. Provided request ID preserved
    custom_id = "trace-custom-correlation-id-9988"
    resp2 = client.get("/api/health/", HTTP_X_REQUEST_ID=custom_id)
    assert resp2.headers["X-Request-ID"] == custom_id


@pytest.mark.django_db
def test_backup_system_management_command_creates_verified_artifacts(tmp_path):
    out = io.StringIO()
    backup_root = tmp_path / "test_backups"

    call_command("backup_system", output_dir=str(backup_root), stdout=out)
    output = out.getvalue()
    assert "Backup completed successfully" in output

    backup_dirs = list(backup_root.glob("devforge_backup_*"))
    assert len(backup_dirs) == 1
    backup_dir = backup_dirs[0]

    manifest_file = backup_dir / "manifest.json"
    assert manifest_file.exists()
    with open(manifest_file, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    assert manifest["phase"] == 11
    assert "database" in manifest["artifacts"]
    assert "workspaces" in manifest["artifacts"]
    assert (backup_dir / manifest["artifacts"]["database"]["filename"]).exists()
    assert (backup_dir / manifest["artifacts"]["workspaces"]["filename"]).exists()

    # Check audit log
    audit_entry = AuditLog.objects.filter(action="system.backup_created").first()
    assert audit_entry is not None
    assert audit_entry.resource_type == "Backup"


@pytest.mark.django_db
def test_restore_system_dry_run_requires_confirm(tmp_path):
    backup_root = tmp_path / "test_backups"
    call_command("backup_system", output_dir=str(backup_root), stdout=io.StringIO())
    backup_dir = list(backup_root.glob("devforge_backup_*"))[0]

    # Dry run without --confirm
    out = io.StringIO()
    result = call_command("restore_system", str(backup_dir), stdout=out)
    output = out.getvalue()
    assert "RESTORE PREVIEW" in output
    assert "DRY RUN" in output
    assert "pass --confirm" in result


@pytest.mark.django_db
def test_restore_system_with_confirm_executes_safely(tmp_path):
    backup_root = tmp_path / "test_backups"
    call_command("backup_system", output_dir=str(backup_root), stdout=io.StringIO())
    backup_dir = list(backup_root.glob("devforge_backup_*"))[0]

    # Confirmed restore
    out = io.StringIO()
    result = call_command("restore_system", str(backup_dir), "--confirm", stdout=out)
    output = out.getvalue()
    assert "System restore completed successfully" in output

    # Check audit log
    audit_entry = AuditLog.objects.filter(action="system.restore_executed").first()
    assert audit_entry is not None
    assert audit_entry.resource_type == "Backup"
