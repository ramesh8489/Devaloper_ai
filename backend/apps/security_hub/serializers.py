"""DRF Serializers for Security & Code Quality Hub."""

from __future__ import annotations

from rest_framework import serializers

from apps.security_hub.models import (
    CodeQualityReport,
    DependencyAudit,
    RemediationProposal,
    SecurityFinding,
    SecurityScan,
    SecurityScanLog,
)


class SecurityScanLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = SecurityScanLog
        fields = ["id", "level", "message", "timestamp"]


class SecurityFindingSerializer(serializers.ModelSerializer):
    remediations_count = serializers.SerializerMethodField()

    class Meta:
        model = SecurityFinding
        fields = [
            "id",
            "scan",
            "project",
            "finding_uid",
            "file_path",
            "line_start",
            "line_end",
            "severity",
            "confidence",
            "category",
            "title",
            "description",
            "evidence",
            "potential_impact",
            "recommended_remediation",
            "scanner_source",
            "status",
            "dismissed_reason",
            "metadata",
            "remediations_count",
            "created_at",
            "updated_at",
        ]

    def get_remediations_count(self, obj) -> int:
        return obj.remediations.count()


class DependencyAuditSerializer(serializers.ModelSerializer):
    class Meta:
        model = DependencyAudit
        fields = [
            "id",
            "scan",
            "project",
            "package_name",
            "current_version",
            "ecosystem",
            "is_vulnerable",
            "advisory_id",
            "severity",
            "advisory_summary",
            "fixed_version",
            "recommended_action",
            "created_at",
        ]


class CodeQualityReportSerializer(serializers.ModelSerializer):
    class Meta:
        model = CodeQualityReport
        fields = [
            "id",
            "scan",
            "project",
            "maintainability_index",
            "cyclomatic_complexity_avg",
            "duplicated_blocks_count",
            "missing_tests_count",
            "documentation_coverage_pct",
            "type_safety_coverage_pct",
            "total_lines_of_code",
            "total_files_analyzed",
            "grade",
            "metrics_breakdown",
            "created_at",
        ]


class RemediationProposalSerializer(serializers.ModelSerializer):
    class Meta:
        model = RemediationProposal
        fields = [
            "id",
            "finding",
            "project",
            "target_file",
            "status",
            "original_hash",
            "proposed_hash",
            "diff_content",
            "proposed_code",
            "explanation",
            "approved_by",
            "approved_at",
            "rejection_reason",
            "checkpoint_id",
            "created_at",
            "updated_at",
        ]


class SecurityScanSerializer(serializers.ModelSerializer):
    quality_report = CodeQualityReportSerializer(read_only=True)

    class Meta:
        model = SecurityScan
        fields = [
            "id",
            "project",
            "triggered_by",
            "scan_type",
            "status",
            "privacy_mode",
            "cloud_consent",
            "total_findings",
            "critical_count",
            "high_count",
            "medium_count",
            "low_count",
            "info_count",
            "quality_score",
            "duration_seconds",
            "summary",
            "scanners_used",
            "error_message",
            "quality_report",
            "created_at",
            "updated_at",
            "completed_at",
        ]


class StartScanRequestSerializer(serializers.Serializer):
    project_id = serializers.UUIDField(required=True)
    scan_type = serializers.ChoiceField(
        choices=SecurityScan.ScanType.choices,
        default=SecurityScan.ScanType.FULL,
    )
    privacy_mode = serializers.ChoiceField(
        choices=SecurityScan.PrivacyMode.choices,
        default=SecurityScan.PrivacyMode.LOCAL_ONLY,
    )
    cloud_consent = serializers.BooleanField(default=False)
    run_ai_reviewer = serializers.BooleanField(default=False)
    timeout_seconds = serializers.IntegerField(default=120, min_value=10, max_value=600)


class UpdateFindingStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=SecurityFinding.Status.choices)
    reason = serializers.CharField(required=False, allow_blank=True, default="")


class ProposeRemediationRequestSerializer(serializers.Serializer):
    finding_id = serializers.UUIDField(required=True)
    privacy_mode = serializers.ChoiceField(
        choices=SecurityScan.PrivacyMode.choices,
        default=SecurityScan.PrivacyMode.LOCAL_ONLY,
    )
    cloud_consent = serializers.BooleanField(default=False)


class ApplyRemediationRequestSerializer(serializers.Serializer):
    run_tests = serializers.BooleanField(default=False)


class RejectRemediationRequestSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True, default="")

