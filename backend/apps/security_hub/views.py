"""REST API Views for Security & Code Quality Hub."""

from __future__ import annotations

import logging
from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from ai_engine.security.scanner_engine import SecurityScanEngine
from apps.projects.models import Project
from apps.security_hub.models import (
    CodeQualityReport,
    DependencyAudit,
    RemediationProposal,
    SecurityFinding,
    SecurityScan,
)
from apps.security_hub.serializers import (
    ApplyRemediationRequestSerializer,
    CodeQualityReportSerializer,
    DependencyAuditSerializer,
    ProposeRemediationRequestSerializer,
    RejectRemediationRequestSerializer,
    RemediationProposalSerializer,
    SecurityFindingSerializer,
    SecurityScanLogSerializer,
    SecurityScanSerializer,
    StartScanRequestSerializer,
    UpdateFindingStatusSerializer,
)
from apps.security_hub.services import (
    approve_and_apply_remediation,
    assert_project_access,
    generate_remediation_proposal,
    get_finding_detail,
    get_findings_list,
    get_scan_status,
    reject_remediation,
    start_security_scan,
    update_finding_status,
)
from config.responses import api_error, api_success

logger = logging.getLogger(__name__)


class ScannersAvailableView(APIView):
    """Lists registered security scanners and their runtime availability."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        scanners = SecurityScanEngine.get_available_scanners()
        return api_success([s.model_dump() for s in scanners])


class ScanListCreateView(APIView):
    """Lists recent scans or triggers a new security & quality scan."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        project_id = request.query_params.get("project_id")
        if not project_id:
            return api_error(code="missing_param", message="project_id query parameter is required.", status_code=status.HTTP_400_BAD_REQUEST)

        try:
            project = Project.objects.get(id=project_id)
        except Project.DoesNotExist:
            return api_error(code="not_found", message="Project not found.", status_code=status.HTTP_404_NOT_FOUND)

        try:
            assert_project_access(project, request.user)
        except PermissionDenied as pe:
            return api_error(code="forbidden", message=str(pe), status_code=status.HTTP_403_FORBIDDEN)

        scans = SecurityScan.objects.filter(project=project).order_by("-created_at")[:20]
        serializer = SecurityScanSerializer(scans, many=True)
        return api_success(serializer.data)

    def post(self, request):
        serializer = StartScanRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return api_error(code="validation_error", message="Invalid scan request.", details=serializer.errors, status_code=status.HTTP_400_BAD_REQUEST)

        data = serializer.validated_data
        try:
            project = Project.objects.get(id=data["project_id"])
        except Project.DoesNotExist:
            return api_error(code="not_found", message="Project not found.", status_code=status.HTTP_404_NOT_FOUND)

        try:
            assert_project_access(project, request.user)
        except PermissionDenied as pe:
            return api_error(code="forbidden", message=str(pe), status_code=status.HTTP_403_FORBIDDEN)

        scan = start_security_scan(
            project=project,
            user=request.user,
            scan_type=data["scan_type"],
            privacy_mode=data["privacy_mode"],
            cloud_consent=data["cloud_consent"],
            timeout_seconds=data["timeout_seconds"],
            run_ai_reviewer=data["run_ai_reviewer"],
            request=request,
        )
        return api_success(SecurityScanSerializer(scan).data, status_code=status.HTTP_201_CREATED)


class ScanDetailView(APIView):
    """Retrieves status and summary of a specific scan."""

    permission_classes = [IsAuthenticated]

    def get(self, request, scan_id):
        try:
            scan = get_scan_status(str(scan_id), request.user)
            return api_success(SecurityScanSerializer(scan).data)
        except ValidationError as ve:
            return api_error(code="not_found", message=str(ve), status_code=status.HTTP_404_NOT_FOUND)
        except PermissionDenied as pe:
            return api_error(code="forbidden", message=str(pe), status_code=status.HTTP_403_FORBIDDEN)


class FindingsListView(APIView):
    """Lists findings with optional filtering by severity, category, or status."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        project_id = request.query_params.get("project_id")
        if not project_id:
            return api_error(code="missing_param", message="project_id query parameter is required.", status_code=status.HTTP_400_BAD_REQUEST)

        try:
            project = Project.objects.get(id=project_id)
        except Project.DoesNotExist:
            return api_error(code="not_found", message="Project not found.", status_code=status.HTTP_404_NOT_FOUND)

        try:
            findings = get_findings_list(
                project=project,
                user=request.user,
                scan_id=request.query_params.get("scan_id"),
                severity=request.query_params.get("severity"),
                category=request.query_params.get("category"),
                status=request.query_params.get("status"),
            )
            return api_success(SecurityFindingSerializer(findings, many=True).data)
        except PermissionDenied as pe:
            return api_error(code="forbidden", message=str(pe), status_code=status.HTTP_403_FORBIDDEN)


class FindingDetailView(APIView):
    """Retrieves finding details or updates finding status (dismissal / false positive)."""

    permission_classes = [IsAuthenticated]

    def get(self, request, finding_id):
        try:
            finding = get_finding_detail(str(finding_id), request.user)
            return api_success(SecurityFindingSerializer(finding).data)
        except ValidationError as ve:
            return api_error(code="not_found", message=str(ve), status_code=status.HTTP_404_NOT_FOUND)
        except PermissionDenied as pe:
            return api_error(code="forbidden", message=str(pe), status_code=status.HTTP_403_FORBIDDEN)

    def patch(self, request, finding_id):
        serializer = UpdateFindingStatusSerializer(data=request.data)
        if not serializer.is_valid():
            return api_error(code="validation_error", message="Invalid payload.", details=serializer.errors, status_code=status.HTTP_400_BAD_REQUEST)

        try:
            finding = update_finding_status(
                finding_id=str(finding_id),
                user=request.user,
                status=serializer.validated_data["status"],
                reason=serializer.validated_data.get("reason", ""),
                request=request,
            )
            return api_success(SecurityFindingSerializer(finding).data)
        except ValidationError as ve:
            return api_error(code="bad_request", message=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
        except PermissionDenied as pe:
            return api_error(code="forbidden", message=str(pe), status_code=status.HTTP_403_FORBIDDEN)


class QualityReportView(APIView):
    """Retrieves code quality and maintainability metrics for a scan."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        scan_id = request.query_params.get("scan_id")
        if not scan_id:
            return api_error(code="missing_param", message="scan_id is required.", status_code=status.HTTP_400_BAD_REQUEST)

        try:
            scan = get_scan_status(str(scan_id), request.user)
        except ValidationError as ve:
            return api_error(code="not_found", message=str(ve), status_code=status.HTTP_404_NOT_FOUND)
        except PermissionDenied as pe:
            return api_error(code="forbidden", message=str(pe), status_code=status.HTTP_403_FORBIDDEN)

        report = getattr(scan, "quality_report", None)
        if not report:
            return api_error(code="not_found", message="No quality report found for this scan.", status_code=status.HTTP_404_NOT_FOUND)

        return api_success(CodeQualityReportSerializer(report).data)


class DependencyAuditListView(APIView):
    """Lists scanned dependencies and vulnerability advisories."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        scan_id = request.query_params.get("scan_id")
        if not scan_id:
            return api_error(code="missing_param", message="scan_id is required.", status_code=status.HTTP_400_BAD_REQUEST)

        try:
            scan = get_scan_status(str(scan_id), request.user)
        except ValidationError as ve:
            return api_error(code="not_found", message=str(ve), status_code=status.HTTP_404_NOT_FOUND)
        except PermissionDenied as pe:
            return api_error(code="forbidden", message=str(pe), status_code=status.HTTP_403_FORBIDDEN)

        audits = DependencyAudit.objects.filter(scan=scan)
        return api_success(DependencyAuditSerializer(audits, many=True).data)


class RemediationProposeView(APIView):
    """Generates a proposed remediation patch with unified diff and content hashes."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ProposeRemediationRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return api_error(code="validation_error", message="Invalid request.", details=serializer.errors, status_code=status.HTTP_400_BAD_REQUEST)

        data = serializer.validated_data
        try:
            proposal = generate_remediation_proposal(
                finding_id=str(data["finding_id"]),
                user=request.user,
                privacy_mode=data["privacy_mode"],
                cloud_consent=data["cloud_consent"],
                request=request,
            )
            return api_success(RemediationProposalSerializer(proposal).data, status_code=status.HTTP_201_CREATED)
        except ValidationError as ve:
            return api_error(code="bad_request", message=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
        except PermissionDenied as pe:
            return api_error(code="forbidden", message=str(pe), status_code=status.HTTP_403_FORBIDDEN)


class RemediationListView(APIView):
    """Lists remediation proposals for a finding or project."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        project_id = request.query_params.get("project_id")
        finding_id = request.query_params.get("finding_id")

        if not project_id and not finding_id:
            return api_error(code="missing_param", message="project_id or finding_id is required.", status_code=status.HTTP_400_BAD_REQUEST)

        qs = RemediationProposal.objects.all()
        if finding_id:
            finding = get_finding_detail(str(finding_id), request.user)
            qs = qs.filter(finding=finding)
        elif project_id:
            try:
                project = Project.objects.get(id=project_id)
                assert_project_access(project, request.user)
                qs = qs.filter(project=project)
            except Project.DoesNotExist:
                return api_error(code="not_found", message="Project not found.", status_code=status.HTTP_404_NOT_FOUND)
            except PermissionDenied as pe:
                return api_error(code="forbidden", message=str(pe), status_code=status.HTTP_403_FORBIDDEN)

        return api_success(RemediationProposalSerializer(qs, many=True).data)


class RemediationApplyView(APIView):
    """Applies an approved remediation patch to the workspace after hash verification and safety checkpoint."""

    permission_classes = [IsAuthenticated]

    def post(self, request, remediation_id):
        serializer = ApplyRemediationRequestSerializer(data=request.data)
        serializer.is_valid()
        run_tests = serializer.validated_data.get("run_tests", False) if serializer.is_valid() else False

        try:
            remediation = approve_and_apply_remediation(
                remediation_id=str(remediation_id),
                user=request.user,
                run_tests=run_tests,
                request=request,
            )
            return api_success(RemediationProposalSerializer(remediation).data)
        except ValidationError as ve:
            return api_error(code="bad_request", message=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
        except PermissionDenied as pe:
            return api_error(code="forbidden", message=str(pe), status_code=status.HTTP_403_FORBIDDEN)


class RemediationRejectView(APIView):
    """Rejects a proposed remediation patch."""

    permission_classes = [IsAuthenticated]

    def post(self, request, remediation_id):
        serializer = RejectRemediationRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return api_error(code="validation_error", message="Invalid payload.", details=serializer.errors, status_code=status.HTTP_400_BAD_REQUEST)

        try:
            remediation = reject_remediation(
                remediation_id=str(remediation_id),
                user=request.user,
                reason=serializer.validated_data.get("reason", ""),
                request=request,
            )
            return api_success(RemediationProposalSerializer(remediation).data)
        except ValidationError as ve:
            return api_error(code="bad_request", message=str(ve), status_code=status.HTTP_400_BAD_REQUEST)
        except PermissionDenied as pe:
            return api_error(code="forbidden", message=str(pe), status_code=status.HTTP_403_FORBIDDEN)


class ScanLogsView(APIView):
    """Retrieves redacted log messages for a scan."""

    permission_classes = [IsAuthenticated]

    def get(self, request, scan_id):
        try:
            scan = get_scan_status(str(scan_id), request.user)
            logs = scan.logs.all().order_by("timestamp")
            return api_success(SecurityScanLogSerializer(logs, many=True).data)
        except ValidationError as ve:
            return api_error(code="not_found", message=str(ve), status_code=status.HTTP_404_NOT_FOUND)
        except PermissionDenied as pe:
            return api_error(code="forbidden", message=str(pe), status_code=status.HTTP_403_FORBIDDEN)

