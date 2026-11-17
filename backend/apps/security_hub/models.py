"""Database models for Security & Code Quality Hub."""

from __future__ import annotations

import uuid
from django.conf import settings
from django.db import models


class SecurityScan(models.Model):
    """Execution record for an automated workspace security and code quality scan."""

    class ScanType(models.TextChoices):
        FULL = "full", "Full Security & Quality Scan"
        SECURITY_ONLY = "security_only", "Vulnerability & Secret Scan"
        QUALITY_ONLY = "quality_only", "Code Quality & Maintainability"
        DEPENDENCY_ONLY = "dependency_only", "Dependency Audit Only"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        RUNNING = "running", "Running"
        COMPLETED = "completed", "Completed"
        FAILED = "failed", "Failed"
        CANCELLED = "cancelled", "Cancelled"

    class PrivacyMode(models.TextChoices):
        LOCAL_ONLY = "local_only", "Local Only (No Cloud)"
        HYBRID = "hybrid", "Hybrid"
        CLOUD_ONLY = "cloud_only", "Cloud Only"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    project = models.ForeignKey(
        "projects.Project",
        on_delete=models.CASCADE,
        related_name="security_scans",
    )
    triggered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="security_scans",
    )
    scan_type = models.CharField(
        max_length=32,
        choices=ScanType.choices,
        default=ScanType.FULL,
    )
    status = models.CharField(
        max_length=32,
        choices=Status.choices,
        default=Status.PENDING,
    )
    privacy_mode = models.CharField(
        max_length=32,
        choices=PrivacyMode.choices,
        default=PrivacyMode.LOCAL_ONLY,
    )
    cloud_consent = models.BooleanField(default=False)
    total_findings = models.IntegerField(default=0)
    critical_count = models.IntegerField(default=0)
    high_count = models.IntegerField(default=0)
    medium_count = models.IntegerField(default=0)
    low_count = models.IntegerField(default=0)
    info_count = models.IntegerField(default=0)
    quality_score = models.FloatField(default=100.0)
    duration_seconds = models.FloatField(default=0.0)
    summary = models.TextField(blank=True, default="")
    scanners_used = models.JSONField(default=list, blank=True)
    error_message = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Security Scan"
        verbose_name_plural = "Security Scans"

    def __str__(self) -> str:
        return f"Scan {self.id} [{self.scan_type}] - {self.status}"


class SecurityFinding(models.Model):
    """Individual security vulnerability, credential leak, or code defect finding."""

    class Severity(models.TextChoices):
        CRITICAL = "critical", "Critical"
        HIGH = "high", "High"
        MEDIUM = "medium", "Medium"
        LOW = "low", "Low"
        INFORMATIONAL = "informational", "Informational"

    class Confidence(models.TextChoices):
        CONFIRMED = "confirmed", "Confirmed"
        HIGH = "high", "High"
        MEDIUM = "medium", "Medium"
        LOW = "low", "Low"
        TENTATIVE = "tentative", "Tentative"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        IN_REVIEW = "in_review", "In Review"
        REMEDIATED = "remediated", "Remediated"
        DISMISSED = "dismissed", "Dismissed"
        FALSE_POSITIVE = "false_positive", "False Positive"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    scan = models.ForeignKey(
        SecurityScan,
        on_delete=models.CASCADE,
        related_name="findings",
    )
    project = models.ForeignKey(
        "projects.Project",
        on_delete=models.CASCADE,
        related_name="security_findings",
    )
    finding_uid = models.CharField(max_length=64, db_index=True)
    file_path = models.CharField(max_length=500)
    line_start = models.IntegerField(null=True, blank=True)
    line_end = models.IntegerField(null=True, blank=True)
    severity = models.CharField(
        max_length=16,
        choices=Severity.choices,
        default=Severity.MEDIUM,
    )
    confidence = models.CharField(
        max_length=16,
        choices=Confidence.choices,
        default=Confidence.CONFIRMED,
    )
    category = models.CharField(max_length=64, db_index=True)
    title = models.CharField(max_length=255)
    description = models.TextField()
    evidence = models.TextField(blank=True, default="")
    potential_impact = models.TextField(blank=True, default="")
    recommended_remediation = models.TextField(blank=True, default="")
    scanner_source = models.CharField(max_length=64, default="static_analyzer")
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.OPEN,
    )
    dismissed_reason = models.TextField(blank=True, default="")
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Security Finding"
        verbose_name_plural = "Security Findings"

    def __str__(self) -> str:
        return f"[{self.severity.upper()}] {self.title} ({self.file_path})"


class DependencyAudit(models.Model):
    """Scanned dependency record indicating vulnerability status and remediation."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    scan = models.ForeignKey(
        SecurityScan,
        on_delete=models.CASCADE,
        related_name="dependency_audits",
    )
    project = models.ForeignKey(
        "projects.Project",
        on_delete=models.CASCADE,
        related_name="dependency_audits",
    )
    package_name = models.CharField(max_length=128)
    current_version = models.CharField(max_length=64, default="unknown")
    ecosystem = models.CharField(max_length=32, default="pypi")
    is_vulnerable = models.BooleanField(default=False)
    advisory_id = models.CharField(max_length=64, blank=True, default="")
    severity = models.CharField(max_length=32, default="informational")
    advisory_summary = models.TextField(blank=True, default="")
    fixed_version = models.CharField(max_length=64, blank=True, default="")
    recommended_action = models.CharField(max_length=255, default="Keep up-to-date")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["package_name"]
        verbose_name = "Dependency Audit"
        verbose_name_plural = "Dependency Audits"

    def __str__(self) -> str:
        return f"{self.package_name} ({self.current_version}) - {'VULNERABLE' if self.is_vulnerable else 'OK'}"


class CodeQualityReport(models.Model):
    """Aggregated maintainability, complexity, and coverage report for a scan."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    scan = models.OneToOneField(
        SecurityScan,
        on_delete=models.CASCADE,
        related_name="quality_report",
    )
    project = models.ForeignKey(
        "projects.Project",
        on_delete=models.CASCADE,
        related_name="quality_reports",
    )
    maintainability_index = models.FloatField(default=100.0)
    cyclomatic_complexity_avg = models.FloatField(default=1.0)
    duplicated_blocks_count = models.IntegerField(default=0)
    missing_tests_count = models.IntegerField(default=0)
    documentation_coverage_pct = models.FloatField(default=100.0)
    type_safety_coverage_pct = models.FloatField(default=100.0)
    total_lines_of_code = models.IntegerField(default=0)
    total_files_analyzed = models.IntegerField(default=0)
    grade = models.CharField(max_length=8, default="A")
    metrics_breakdown = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Code Quality Report"
        verbose_name_plural = "Code Quality Reports"

    def __str__(self) -> str:
        return f"Quality Report [{self.grade}] Score: {self.maintainability_index}"


class RemediationProposal(models.Model):
    """Proposed remediation patch for a finding requiring user approval before application."""

    class Status(models.TextChoices):
        PROPOSED = "proposed", "Proposed"
        APPROVED = "approved", "Approved"
        APPLIED = "applied", "Applied"
        REJECTED = "rejected", "Rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    finding = models.ForeignKey(
        SecurityFinding,
        on_delete=models.CASCADE,
        related_name="remediations",
    )
    project = models.ForeignKey(
        "projects.Project",
        on_delete=models.CASCADE,
        related_name="remediation_proposals",
    )
    target_file = models.CharField(max_length=500)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PROPOSED,
    )
    original_hash = models.CharField(max_length=64)
    proposed_hash = models.CharField(max_length=64)
    diff_content = models.TextField()
    proposed_code = models.TextField()
    explanation = models.TextField(blank=True, default="")
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approved_remediations",
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    rejection_reason = models.TextField(blank=True, default="")
    checkpoint_id = models.CharField(max_length=64, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Remediation Proposal"
        verbose_name_plural = "Remediation Proposals"

    def __str__(self) -> str:
        return f"Remediation for {self.finding.title} [{self.status}]"


class SecurityScanLog(models.Model):
    """Log entry during security scanning with sensitive information redacted."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    scan = models.ForeignKey(
        SecurityScan,
        on_delete=models.CASCADE,
        related_name="logs",
    )
    level = models.CharField(max_length=16, default="info")
    message = models.TextField()
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["timestamp"]
        verbose_name = "Security Scan Log"
        verbose_name_plural = "Security Scan Logs"

    def __str__(self) -> str:
        return f"[{self.level.upper()}] {self.message[:60]}"

