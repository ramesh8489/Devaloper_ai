"""Business services for Security & Code Quality Hub."""

from __future__ import annotations

import logging
import time
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from ai_engine.code_generation.workspace_manager import WorkspaceManager
from ai_engine.providers.base import AIExecutionMode
from ai_engine.security.ai_reviewer import AISecurityReviewer
from ai_engine.security.contracts import (
    ConfidenceLevel,
    FindingCategory,
    FindingStatus,
    ScanStatus,
    ScanType,
    SecurityFindingDoc,
    SeverityLevel,
)
from ai_engine.security.pattern_rules import redact_secret
from ai_engine.security.remediation_generator import (
    RemediationGenerator,
    compute_sha256,
)
from ai_engine.security.scanner_engine import SecurityScanEngine
from apps.audit.services import log_audit_event
from apps.projects.models import Project
from apps.security_hub.models import (
    CodeQualityReport,
    DependencyAudit,
    RemediationProposal,
    SecurityFinding,
    SecurityScan,
    SecurityScanLog,
)

logger = logging.getLogger(__name__)


def assert_project_access(project: Project, user) -> None:
    """Verifies that the authenticated user owns or has access to the project."""
    if project.owner != user and not getattr(user, "is_superuser", False):
        raise PermissionDenied("You do not have permission to access security features for this project.")


def log_scan_step(scan: SecurityScan, message: str, level: str = "info") -> SecurityScanLog:
    """Records a sanitized scan log event."""
    # Redact any accidental tokens or passwords from logs
    clean_msg = redact_secret(message, "")
    for word in ("password", "secret", "key", "token"):
        if f"{word}=" in clean_msg.lower():
            clean_msg = redact_secret(clean_msg, clean_msg)
    return SecurityScanLog.objects.create(scan=scan, level=level, message=clean_msg[:500])


def start_security_scan(
    project: Project,
    user,
    scan_type: str = SecurityScan.ScanType.FULL,
    privacy_mode: str = SecurityScan.PrivacyMode.LOCAL_ONLY,
    cloud_consent: bool = False,
    timeout_seconds: int = 120,
    run_ai_reviewer: bool = False,
    request=None,
) -> SecurityScan:
    """Initiates and executes a workspace security and code quality scan."""
    assert_project_access(project, user)

    scan = SecurityScan.objects.create(
        project=project,
        triggered_by=user,
        scan_type=scan_type,
        status=SecurityScan.Status.RUNNING,
        privacy_mode=privacy_mode,
        cloud_consent=cloud_consent,
    )

    log_scan_step(scan, f"Security scan started with type: {scan_type}, privacy: {privacy_mode}")
    log_audit_event(
        action="security.scan_started",
        resource_type="SecurityScan",
        resource_id=str(scan.id),
        actor=user,
        request=request,
        details={"project_id": str(project.id), "scan_type": scan_type},
    )

    try:
        workspace = WorkspaceManager(str(project.id))
        engine = SecurityScanEngine(workspace)

        # Parse scan type contract
        try:
            parsed_scan_type = ScanType(scan_type)
        except ValueError:
            parsed_scan_type = ScanType.FULL

        findings_docs, dep_items, quality_metrics, summary = engine.scan_workspace(
            scan_id=str(scan.id),
            project_id=str(project.id),
            scan_type=parsed_scan_type,
            timeout_seconds=timeout_seconds,
        )

        # Optional AI contextual review for high/critical findings
        if run_ai_reviewer:
            log_scan_step(scan, "Invoking AI Security Reviewer on critical findings...")
            mode_enum = AIExecutionMode(privacy_mode)
            ai_reviewer = AISecurityReviewer()
            enriched_findings: list[SecurityFindingDoc] = []

            for doc in findings_docs:
                if doc.severity in (SeverityLevel.CRITICAL, SeverityLevel.HIGH):
                    try:
                        enriched = ai_reviewer.review_finding_context(
                            doc,
                            workspace=workspace,
                            execution_mode=mode_enum,
                            cloud_consent=cloud_consent,
                        )
                        enriched_findings.append(enriched)
                    except Exception as ai_err:
                        logger.warning("AI Review failed for finding %s: %s", doc.id, ai_err)
                        enriched_findings.append(doc)
                else:
                    enriched_findings.append(doc)
            findings_docs = enriched_findings

        # Persist findings to database
        with transaction.atomic():
            finding_records = [
                SecurityFinding(
                    scan=scan,
                    project=project,
                    finding_uid=doc.id,
                    file_path=doc.file_path,
                    line_start=doc.line_start,
                    line_end=doc.line_end,
                    severity=doc.severity.value,
                    confidence=doc.confidence.value,
                    category=doc.category.value,
                    title=doc.title,
                    description=doc.description,
                    evidence=doc.evidence,
                    potential_impact=doc.potential_impact,
                    recommended_remediation=doc.recommended_remediation,
                    scanner_source=doc.scanner_source,
                    status=doc.status.value,
                    metadata=doc.metadata,
                )
                for doc in findings_docs
            ]
            SecurityFinding.objects.bulk_create(finding_records)

            # Persist dependencies
            dep_records = [
                DependencyAudit(
                    scan=scan,
                    project=project,
                    package_name=d.package_name,
                    current_version=d.current_version,
                    ecosystem=d.ecosystem,
                    is_vulnerable=d.is_vulnerable,
                    advisory_id=d.advisory_id or "",
                    severity=d.severity.value,
                    advisory_summary=d.advisory_summary,
                    fixed_version=d.fixed_version or "",
                    recommended_action=d.recommended_action,
                )
                for d in dep_items
            ]
            DependencyAudit.objects.bulk_create(dep_records)

            # Persist Code Quality Report
            CodeQualityReport.objects.create(
                scan=scan,
                project=project,
                maintainability_index=quality_metrics.maintainability_index,
                cyclomatic_complexity_avg=quality_metrics.cyclomatic_complexity_avg,
                duplicated_blocks_count=quality_metrics.duplicated_blocks_count,
                missing_tests_count=quality_metrics.missing_tests_count,
                documentation_coverage_pct=quality_metrics.documentation_coverage_pct,
                type_safety_coverage_pct=quality_metrics.type_safety_coverage_pct,
                total_lines_of_code=quality_metrics.total_lines_of_code,
                total_files_analyzed=quality_metrics.total_files_analyzed,
                grade=quality_metrics.grade,
                metrics_breakdown=quality_metrics.metrics_breakdown,
            )

            # Update scan record
            scan.total_findings = summary.total_findings
            scan.critical_count = summary.critical_count
            scan.high_count = summary.high_count
            scan.medium_count = summary.medium_count
            scan.low_count = summary.low_count
            scan.info_count = summary.info_count
            scan.quality_score = summary.quality_score
            scan.duration_seconds = summary.duration_seconds
            scan.scanners_used = summary.scanners_used
            scan.status = SecurityScan.Status.COMPLETED
            scan.completed_at = timezone.now()
            scan.save()

        log_scan_step(
            scan,
            f"Scan completed successfully: {summary.total_findings} findings identified. Score: {summary.quality_score}/100",
        )
        log_audit_event(
            action="security.scan_completed",
            resource_type="SecurityScan",
            resource_id=str(scan.id),
            actor=user,
            request=request,
            details={
                "total_findings": summary.total_findings,
                "critical": summary.critical_count,
                "score": summary.quality_score,
            },
        )
        return scan

    except Exception as exc:
        logger.error("Security scan failed: %s", exc, exc_info=True)
        scan.status = SecurityScan.Status.FAILED
        scan.error_message = str(exc)
        scan.completed_at = timezone.now()
        scan.save()
        log_scan_step(scan, f"Scan failed: {exc}", level="error")
        return scan


def get_scan_status(scan_id: str, user) -> SecurityScan:
    """Retrieves a security scan ensuring project ownership."""
    try:
        scan = SecurityScan.objects.select_related("project").get(id=scan_id)
    except SecurityScan.DoesNotExist:
        raise ValidationError("Security scan not found.")
    assert_project_access(scan.project, user)
    return scan


def get_findings_list(
    project: Project,
    user,
    scan_id: str | None = None,
    severity: str | None = None,
    category: str | None = None,
    status: str | None = None,
):
    """Filters findings for a project with optional criteria."""
    assert_project_access(project, user)
    qs = SecurityFinding.objects.filter(project=project)
    if scan_id:
        qs = qs.filter(scan_id=scan_id)
    if severity:
        qs = qs.filter(severity=severity.lower())
    if category:
        qs = qs.filter(category=category.lower())
    if status:
        qs = qs.filter(status=status.lower())
    return qs


def get_finding_detail(finding_id: str, user) -> SecurityFinding:
    """Retrieves finding details ensuring user ownership."""
    try:
        finding = SecurityFinding.objects.select_related("project", "scan").get(id=finding_id)
    except SecurityFinding.DoesNotExist:
        raise ValidationError("Security finding not found.")
    assert_project_access(finding.project, user)
    return finding


def update_finding_status(
    finding_id: str,
    user,
    status: str,
    reason: str = "",
    request=None,
) -> SecurityFinding:
    """Updates finding status (e.g. dismissed, false positive)."""
    finding = get_finding_detail(finding_id, user)
    valid_statuses = [c[0] for c in SecurityFinding.Status.choices]
    if status not in valid_statuses:
        raise ValidationError(f"Invalid status '{status}'. Must be one of {valid_statuses}")

    finding.status = status
    if reason:
        finding.dismissed_reason = reason
    finding.save()

    log_audit_event(
        action="security.finding_status_updated",
        resource_type="SecurityFinding",
        resource_id=str(finding.id),
        actor=user,
        request=request,
        details={"status": status, "reason": reason},
    )
    return finding


def generate_remediation_proposal(
    finding_id: str,
    user,
    privacy_mode: str = "local_only",
    cloud_consent: bool = False,
    request=None,
) -> RemediationProposal:
    """Generates a verifiable code patch for a finding with unified diff and content hashes."""
    finding = get_finding_detail(finding_id, user)
    workspace = WorkspaceManager(str(finding.project.id))

    # Convert finding model to finding doc
    doc = SecurityFindingDoc(
        id=finding.finding_uid,
        file_path=finding.file_path,
        line_start=finding.line_start,
        line_end=finding.line_end,
        severity=SeverityLevel(finding.severity),
        confidence=ConfidenceLevel(finding.confidence),
        category=FindingCategory(finding.category),
        title=finding.title,
        description=finding.description,
        evidence=finding.evidence,
        potential_impact=finding.potential_impact,
        recommended_remediation=finding.recommended_remediation,
        scanner_source=finding.scanner_source,
        status=FindingStatus(finding.status),
        metadata=finding.metadata,
    )

    generator = RemediationGenerator()
    proposal_doc = generator.generate_proposal(
        finding=doc,
        workspace=workspace,
        execution_mode=AIExecutionMode(privacy_mode),
        cloud_consent=cloud_consent,
    )

    proposal = RemediationProposal.objects.create(
        finding=finding,
        project=finding.project,
        target_file=proposal_doc.target_file,
        status=RemediationProposal.Status.PROPOSED,
        original_hash=proposal_doc.original_hash,
        proposed_hash=proposal_doc.proposed_hash,
        diff_content=proposal_doc.diff_content,
        proposed_code=proposal_doc.proposed_code,
        explanation=proposal_doc.explanation,
    )

    log_audit_event(
        action="security.remediation_proposed",
        resource_type="RemediationProposal",
        resource_id=str(proposal.id),
        actor=user,
        request=request,
        details={"finding_id": str(finding.id), "target_file": proposal.target_file},
    )
    return proposal


@transaction.atomic
def approve_and_apply_remediation(
    remediation_id: str,
    user,
    run_tests: bool = False,
    request=None,
) -> RemediationProposal:
    """
    Applies an approved remediation patch to the workspace after verifying exact content hashes.
    Automatically creates a Phase 8 Git safety checkpoint prior to file modification.
    """
    try:
        remediation = RemediationProposal.objects.select_related("project", "finding").get(id=remediation_id)
    except RemediationProposal.DoesNotExist:
        raise ValidationError("Remediation proposal not found.")

    assert_project_access(remediation.project, user)

    if remediation.status == RemediationProposal.Status.APPLIED:
        return remediation

    workspace = WorkspaceManager(str(remediation.project.id))

    # 1. Content Hash Verification
    current_content = workspace.read_file(remediation.target_file)
    current_hash = compute_sha256(current_content)

    if current_hash != remediation.original_hash:
        raise ValidationError(
            f"Content hash mismatch for '{remediation.target_file}'. "
            "The file was modified after this remediation proposal was generated. "
            "Please generate a fresh proposal before applying."
        )

    # 2. Phase 8 Safety Checkpoint
    checkpoint_id = ""
    try:
        from apps.vcs_hub.services import create_project_checkpoint
        cp = create_project_checkpoint(
            project=remediation.project,
            user=user,
            trigger_reason="pre_repair",
            message=f"Safety checkpoint before applying remediation for finding: {remediation.finding.title}",
            associated_id=str(remediation.id),
        )
        checkpoint_id = cp.checkpoint_id
    except Exception as cp_err:
        logger.warning("Could not create pre-remediation checkpoint: %s", cp_err)

    # 3. Apply Patch
    workspace.write_file(remediation.target_file, remediation.proposed_code)

    # 4. Update Proposal and Finding records
    remediation.status = RemediationProposal.Status.APPLIED
    remediation.approved_by = user
    remediation.approved_at = timezone.now()
    remediation.checkpoint_id = checkpoint_id
    remediation.save()

    finding = remediation.finding
    finding.status = SecurityFinding.Status.REMEDIATED
    finding.save()

    log_audit_event(
        action="security.remediation_applied",
        resource_type="RemediationProposal",
        resource_id=str(remediation.id),
        actor=user,
        request=request,
        details={
            "finding_id": str(finding.id),
            "target_file": remediation.target_file,
            "checkpoint_id": checkpoint_id,
        },
    )

    # 5. Optional verification tests execution (Phase 6 integration)
    if run_tests:
        try:
            from apps.testing_hub.services import start_test_run
            start_test_run(project=remediation.project, user=user)
        except Exception as test_err:
            logger.warning("Post-remediation test run failed to trigger: %s", test_err)

    return remediation


def reject_remediation(
    remediation_id: str,
    user,
    reason: str = "",
    request=None,
) -> RemediationProposal:
    """Rejects a proposed remediation patch."""
    try:
        remediation = RemediationProposal.objects.select_related("project", "finding").get(id=remediation_id)
    except RemediationProposal.DoesNotExist:
        raise ValidationError("Remediation proposal not found.")

    assert_project_access(remediation.project, user)

    remediation.status = RemediationProposal.Status.REJECTED
    remediation.rejection_reason = reason
    remediation.save()

    log_audit_event(
        action="security.remediation_rejected",
        resource_type="RemediationProposal",
        resource_id=str(remediation.id),
        actor=user,
        request=request,
        details={"finding_id": str(remediation.finding_id), "reason": reason},
    )
    return remediation

