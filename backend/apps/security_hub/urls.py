"""URL routing for Security & Code Quality Hub."""

from django.urls import path

from apps.security_hub.views import (
    DependencyAuditListView,
    FindingDetailView,
    FindingsListView,
    QualityReportView,
    RemediationApplyView,
    RemediationListView,
    RemediationProposeView,
    RemediationRejectView,
    ScanDetailView,
    ScanListCreateView,
    ScanLogsView,
    ScannersAvailableView,
)

security_urlpatterns = [
    path("scanners/", ScannersAvailableView.as_view(), name="security-scanners-available"),
    path("scans/", ScanListCreateView.as_view(), name="security-scan-list-create"),
    path("scans/<uuid:scan_id>/", ScanDetailView.as_view(), name="security-scan-detail"),
    path("scans/<uuid:scan_id>/logs/", ScanLogsView.as_view(), name="security-scan-logs"),
    path("findings/", FindingsListView.as_view(), name="security-findings-list"),
    path("findings/<uuid:finding_id>/", FindingDetailView.as_view(), name="security-finding-detail"),
    path("reports/quality/", QualityReportView.as_view(), name="security-quality-report"),
    path("dependencies/", DependencyAuditListView.as_view(), name="security-dependencies-list"),
    path("remediations/", RemediationListView.as_view(), name="security-remediations-list"),
    path("remediations/propose/", RemediationProposeView.as_view(), name="security-remediations-propose"),
    path("remediations/<uuid:remediation_id>/apply/", RemediationApplyView.as_view(), name="security-remediations-apply"),
    path("remediations/<uuid:remediation_id>/reject/", RemediationRejectView.as_view(), name="security-remediations-reject"),
]

