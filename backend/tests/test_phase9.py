"""Unit and integration tests for Phase 9: Security Review, Vulnerability Detection & Code Quality."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import uuid
from pathlib import Path

import pytest
from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APIClient

from ai_engine.code_generation.workspace_manager import WorkspaceManager
from ai_engine.providers.base import AIExecutionMode, CloudConsentRequiredError
from ai_engine.security.ai_reviewer import AISecurityReviewer
from ai_engine.security.contracts import (
    ConfidenceLevel,
    FindingCategory,
    ScanType,
    SecurityFindingDoc,
    SeverityLevel,
)
from ai_engine.security.pattern_rules import (
    DependencyAuditor,
    DockerSecurityAnalyzer,
    JSSecurityAnalyzer,
    PythonASTSecurityAnalyzer,
    SecretScanner,
    redact_secret,
)
from ai_engine.security.remediation_generator import (
    RemediationGenerator,
    compute_sha256,
)
from ai_engine.security.scanner_engine import SecurityScanEngine
from apps.projects.models import Project
from apps.security_hub.models import (
    RemediationProposal,
    SecurityFinding,
    SecurityScan,
)
from apps.security_hub.services import (
    approve_and_apply_remediation,
    generate_remediation_proposal,
    get_findings_list,
    start_security_scan,
)

User = get_user_model()
pytestmark = pytest.mark.django_db


@pytest.fixture
def test_user():
    return User.objects.create_user(
        username="sec_dev@devforge.ai",
        email="sec_dev@devforge.ai",
        password="ValidPassword123!",
    )


@pytest.fixture
def other_user():
    return User.objects.create_user(
        username="attacker@devforge.ai",
        email="attacker@devforge.ai",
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
    temp_dir = tempfile.mkdtemp(prefix="devforge_sec_test_")
    project = Project.objects.create(
        name="Security Test Workspace",
        description="Testing Phase 9 security scanning",
        owner=test_user,
    )
    # Ensure workspace directory exists
    wm = WorkspaceManager(str(project.id))
    os.makedirs(wm.project_root, exist_ok=True)

    yield project

    # Cleanup
    if os.path.exists(wm.project_root):
        shutil.rmtree(wm.project_root, ignore_errors=True)
    if os.path.exists(temp_dir):
        shutil.rmtree(temp_dir, ignore_errors=True)


# ---------------------------------------------------------------------------
# 1. Secret & Credential Detection Tests
# ---------------------------------------------------------------------------

def test_secret_scanner_detects_credentials_and_redacts():
    content = (
        'aws_access_key_id = "AKIA1234567890ABCDEF"\n'
        'github_token = "ghp_1234567890abcdefghijklmnopqrstuvwxyzAB"\n'
        'api_key = "sk_live_123456789012345678901234"\n'
        'normal_var = "hello world"\n'
    )
    findings = SecretScanner.scan_file("config.py", content)
    assert len(findings) >= 2

    # Verify redaction
    for f in findings:
        assert "REDACTED" in f.evidence
        assert "AKIA1234567890ABCDEF" not in f.evidence
        assert "ghp_1234567890" not in f.evidence


# ---------------------------------------------------------------------------
# 2. Python AST Security Analysis Tests
# ---------------------------------------------------------------------------

def test_ast_detects_sqli_subprocess_and_pickle():
    code = (
        "import subprocess\n"
        "import pickle\n"
        "import sqlite3\n"
        "\n"
        "def run_command(cmd):\n"
        "    subprocess.run(cmd, shell=True)\n"
        "\n"
        "def load_payload(data):\n"
        "    return pickle.loads(data)\n"
        "\n"
        "def find_user(conn, username):\n"
        '    cursor = conn.cursor()\n'
        '    cursor.execute(f"SELECT * FROM users WHERE name = \'{username}\'")\n'
    )
    lines = code.splitlines()
    import ast
    tree = ast.parse(code)
    analyzer = PythonASTSecurityAnalyzer("app/vulnerable.py", lines)
    analyzer.visit(tree)

    categories = [f.category for f in analyzer.findings]
    assert FindingCategory.SUBPROCESS_INJECTION in categories
    assert FindingCategory.INSECURE_DESERIALIZATION in categories
    assert FindingCategory.SQL_INJECTION in categories


def test_ast_detects_code_quality_and_complexity():
    code = (
        "def complex_function(a, b, c):\n"
        "    try:\n"
        "        if a > 0:\n"
        "            for i in range(b):\n"
        "                if i % 2 == 0:\n"
        "                    while c > 0:\n"
        "                        c -= 1\n"
        "        else:\n"
        "            return False\n"
        "    except:\n"
        "        pass\n"
    )
    lines = code.splitlines()
    import ast
    tree = ast.parse(code)
    analyzer = PythonASTSecurityAnalyzer("app/complex.py", lines)
    analyzer.visit(tree)

    categories = [f.category for f in analyzer.findings]
    assert FindingCategory.ERROR_HANDLING in categories  # Bare except
    assert FindingCategory.DOCUMENTATION in categories   # Missing docstring


# ---------------------------------------------------------------------------
# 3. JS/TS and Dockerfile Scanner Tests
# ---------------------------------------------------------------------------

def test_js_scanner_detects_xss():
    js_code = (
        "import React from 'react';\n"
        "function UserBio({ bio }) {\n"
        "  return <div dangerouslySetInnerHTML={{ __html: bio }} />;\n"
        "}\n"
    )
    findings = JSSecurityAnalyzer.scan_file("UserBio.tsx", js_code)
    assert len(findings) == 1
    assert findings[0].category == FindingCategory.XSS
    assert findings[0].severity == SeverityLevel.HIGH


def test_dockerfile_scanner_detects_root_and_missing_healthcheck():
    dockerfile = (
        "FROM python:3.13-slim\n"
        "WORKDIR /app\n"
        "COPY . .\n"
        "USER root\n"
        'CMD ["python", "main.py"]\n'
    )
    findings = DockerSecurityAnalyzer.scan_dockerfile("Dockerfile", dockerfile)
    titles = [f.title for f in findings]
    assert any("root" in t.lower() for t in titles)
    assert any("healthcheck" in t.lower() for t in titles)


# ---------------------------------------------------------------------------
# 4. Dependency Auditor Tests
# ---------------------------------------------------------------------------

def test_dependency_auditor_detects_vulnerable_packages():
    reqs = (
        "requests==2.28.0\n"
        "django==4.2.5\n"
        "click==8.1.7\n"
    )
    deps, findings = DependencyAuditor.audit_python_requirements("requirements.txt", reqs)
    assert len(deps) == 3
    vuln_deps = [d for d in deps if d.is_vulnerable]
    assert len(vuln_deps) >= 2  # requests and django are vulnerable
    assert any(f.category == FindingCategory.DEPENDENCY_VULNERABILITY for f in findings)


# ---------------------------------------------------------------------------
# 5. Full Workspace Scan Execution & Summary
# ---------------------------------------------------------------------------

def test_full_workspace_scan_engine(temp_project):
    wm = WorkspaceManager(str(temp_project.id))
    wm.write_file("app.py", "import subprocess\nsubprocess.run('ls', shell=True)\n")
    wm.write_file("config.py", 'API_KEY = "AKIA9999999999ZZZZZZ"\n')
    wm.write_file("requirements.txt", "django==4.2.1\n")

    engine = SecurityScanEngine(wm)
    findings, deps, metrics, summary = engine.scan_workspace(
        scan_id="test-scan-1",
        project_id=str(temp_project.id),
        scan_type=ScanType.FULL,
    )

    assert len(findings) >= 3
    assert summary.critical_count >= 1
    assert metrics.maintainability_index < 100.0
    assert len(deps) >= 1


# ---------------------------------------------------------------------------
# 6. Service Layer: Start Scan & DB Persistence
# ---------------------------------------------------------------------------

def test_start_security_scan_service(temp_project, test_user):
    wm = WorkspaceManager(str(temp_project.id))
    wm.write_file("vuln.py", "eval('1 + 1')\n")

    scan = start_security_scan(
        project=temp_project,
        user=test_user,
        scan_type=SecurityScan.ScanType.FULL,
    )

    assert scan.status == SecurityScan.Status.COMPLETED
    assert scan.total_findings >= 1
    assert scan.findings.count() >= 1
    assert hasattr(scan, "quality_report")
    assert scan.logs.count() >= 2


# ---------------------------------------------------------------------------
# 7. AI Security Reviewer Cloud Consent Invariant
# ---------------------------------------------------------------------------

def test_ai_reviewer_blocks_cloud_without_consent(temp_project):
    reviewer = AISecurityReviewer()
    wm = WorkspaceManager(str(temp_project.id))
    doc = SecurityFindingDoc(
        id="test-f-1",
        file_path="app.py",
        severity=SeverityLevel.HIGH,
        title="Test Flaw",
        description="Testing flaw",
        evidence="sample",
        potential_impact="impact",
        recommended_remediation="fix",
    )

    with pytest.raises(CloudConsentRequiredError):
        reviewer.review_finding_context(
            finding=doc,
            workspace=wm,
            execution_mode=AIExecutionMode.CLOUD_ONLY,
            cloud_consent=False,
        )


# ---------------------------------------------------------------------------
# 8. Remediation Generation & Unified Diff
# ---------------------------------------------------------------------------

def test_remediation_generator_produces_unified_diff(temp_project):
    wm = WorkspaceManager(str(temp_project.id))
    wm.write_file("worker.py", "import subprocess\ndef run():\n    subprocess.run('echo hello', shell=True)\n")

    doc = SecurityFindingDoc(
        id="rem-test-1",
        file_path="worker.py",
        line_start=3,
        severity=SeverityLevel.HIGH,
        category=FindingCategory.SUBPROCESS_INJECTION,
        title="Subprocess shell=True",
        description="Unsafe shell execution",
        evidence="subprocess.run('echo hello', shell=True)",
        potential_impact="Command injection",
        recommended_remediation="Set shell=False",
    )

    gen = RemediationGenerator()
    proposal = gen.generate_proposal(doc, wm)

    assert proposal.status == "proposed"
    assert "shell=False" in proposal.proposed_code
    assert proposal.original_hash != proposal.proposed_hash
    assert "--- a/worker.py" in proposal.diff_content
    assert "+++ b/worker.py" in proposal.diff_content


# ---------------------------------------------------------------------------
# 9. Remediation Content Hash Verification & Phase 8 Checkpoint
# ---------------------------------------------------------------------------

def test_approve_and_apply_remediation_success(temp_project, test_user):
    wm = WorkspaceManager(str(temp_project.id))
    wm.write_file("script.py", "import subprocess\nsubprocess.run('cmd', shell=True)\n")

    scan = start_security_scan(temp_project, test_user)
    finding = scan.findings.filter(category="subprocess_injection").first()
    assert finding is not None

    proposal = generate_remediation_proposal(str(finding.id), test_user)
    assert proposal.status == RemediationProposal.Status.PROPOSED

    # Apply remediation
    applied = approve_and_apply_remediation(str(proposal.id), test_user)
    assert applied.status == RemediationProposal.Status.APPLIED
    assert applied.approved_by == test_user

    # Verify workspace file actually updated
    updated_content = wm.read_file("script.py")
    assert "shell=False" in updated_content

    # Verify finding status updated to REMEDIATED
    finding.refresh_from_db()
    assert finding.status == SecurityFinding.Status.REMEDIATED


def test_approve_remediation_fails_on_hash_mismatch(temp_project, test_user):
    wm = WorkspaceManager(str(temp_project.id))
    wm.write_file("service.py", "import subprocess\nsubprocess.run('date', shell=True)\n")

    scan = start_security_scan(temp_project, test_user)
    finding = scan.findings.filter(category="subprocess_injection").first()
    assert finding is not None

    proposal = generate_remediation_proposal(str(finding.id), test_user)

    # Tamper with file to create hash mismatch
    wm.write_file("service.py", "# Modified externally\nimport subprocess\nsubprocess.run('date', shell=True)\n")

    from rest_framework.exceptions import ValidationError
    with pytest.raises(ValidationError) as exc_info:
        approve_and_apply_remediation(str(proposal.id), test_user)
    assert "Content hash mismatch" in str(exc_info.value)


# ---------------------------------------------------------------------------
# 10. Multi-Tenant Cross-User Isolation
# ---------------------------------------------------------------------------

def test_multi_tenant_isolation_blocks_cross_user_access(temp_project, other_user, other_client):
    wm = WorkspaceManager(str(temp_project.id))
    wm.write_file("api_client.py", 'key = "AKIA1111111111222222"\n')

    scan = start_security_scan(temp_project, temp_project.owner)

    # Other user attempts to fetch scans
    res = other_client.get(f"/api/security/scans/?project_id={temp_project.id}")
    assert res.status_code == status.HTTP_403_FORBIDDEN

    # Other user attempts to start scan on another user's project
    res = other_client.post(
        "/api/security/scans/",
        {"project_id": str(temp_project.id), "scan_type": "full"},
        format="json",
    )
    assert res.status_code == status.HTTP_403_FORBIDDEN


# ---------------------------------------------------------------------------
# 11. REST API Endpoints End-to-End Workflow
# ---------------------------------------------------------------------------

def test_security_rest_api_workflow(temp_project, client_authenticated):
    wm = WorkspaceManager(str(temp_project.id))
    wm.write_file("server.js", 'const cors = require("cors"); app.use(cors({ origin: true, credentials: true }));\n')

    # 1. Available scanners
    res = client_authenticated.get("/api/security/scanners/")
    assert res.status_code == status.HTTP_200_OK
    assert len(res.data["data"]) >= 5

    # 2. Trigger scan
    res = client_authenticated.post(
        "/api/security/scans/",
        {"project_id": str(temp_project.id), "scan_type": "full"},
        format="json",
    )
    assert res.status_code == status.HTTP_201_CREATED
    scan_id = res.data["data"]["id"]

    # 3. Get scan details
    res = client_authenticated.get(f"/api/security/scans/{scan_id}/")
    assert res.status_code == status.HTTP_200_OK
    assert res.data["data"]["status"] == "completed"

    # 4. Get findings
    res = client_authenticated.get(f"/api/security/findings/?project_id={temp_project.id}&scan_id={scan_id}")
    assert res.status_code == status.HTTP_200_OK
    findings = res.data["data"]
    assert len(findings) >= 1
    finding_id = findings[0]["id"]

    # 5. Update finding status (false positive)
    res = client_authenticated.patch(
        f"/api/security/findings/{finding_id}/",
        {"status": "false_positive", "reason": "Expected internal origin"},
        format="json",
    )
    assert res.status_code == status.HTTP_200_OK
    assert res.data["data"]["status"] == "false_positive"

    # 6. Quality report
    res = client_authenticated.get(f"/api/security/reports/quality/?scan_id={scan_id}")
    assert res.status_code == status.HTTP_200_OK
    assert "maintainability_index" in res.data["data"]

    # 7. Scan logs
    res = client_authenticated.get(f"/api/security/scans/{scan_id}/logs/")
    assert res.status_code == status.HTTP_200_OK
    assert len(res.data["data"]) >= 2


def test_reject_remediation_workflow(temp_project, client_authenticated):
    wm = WorkspaceManager(str(temp_project.id))
    wm.write_file("util.py", "import subprocess\nsubprocess.run('ls', shell=True)\n")

    res = client_authenticated.post(
        "/api/security/scans/",
        {"project_id": str(temp_project.id), "scan_type": "full"},
        format="json",
    )
    scan_id = res.data["data"]["id"]

    res = client_authenticated.get(f"/api/security/findings/?project_id={temp_project.id}&scan_id={scan_id}")
    finding_id = res.data["data"][0]["id"]

    # Propose
    res = client_authenticated.post(
        "/api/security/remediations/propose/",
        {"finding_id": finding_id},
        format="json",
    )
    assert res.status_code == status.HTTP_201_CREATED
    rem_id = res.data["data"]["id"]

    # Reject
    res = client_authenticated.post(
        f"/api/security/remediations/{rem_id}/reject/",
        {"reason": "False positive risk; handled by whitelist."},
        format="json",
    )
    assert res.status_code == status.HTTP_200_OK
    assert res.data["data"]["status"] == "rejected"
    assert "False positive risk" in res.data["data"]["rejection_reason"]


def test_dependency_audit_rest_api(temp_project, client_authenticated):
    wm = WorkspaceManager(str(temp_project.id))
    wm.write_file("requirements.txt", "django==4.2.0\nrequests==2.28.0\n")

    res = client_authenticated.post(
        "/api/security/scans/",
        {"project_id": str(temp_project.id), "scan_type": "dependency_only"},
        format="json",
    )
    scan_id = res.data["data"]["id"]

    res = client_authenticated.get(f"/api/security/dependencies/?scan_id={scan_id}")
    assert res.status_code == status.HTTP_200_OK
    deps = res.data["data"]
    assert len(deps) >= 2
    vuln_deps = [d for d in deps if d["is_vulnerable"]]
    assert len(vuln_deps) >= 2

