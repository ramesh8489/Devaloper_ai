"""Pydantic contracts and schemas for Phase 9 Security & Code Quality Review Engine."""

from __future__ import annotations

from enum import Enum
from typing import Any
from pydantic import BaseModel, Field


class SeverityLevel(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFORMATIONAL = "informational"


class ConfidenceLevel(str, Enum):
    CONFIRMED = "confirmed"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    TENTATIVE = "tentative"


class FindingCategory(str, Enum):
    SECRET_LEAK = "secret_leak"
    SQL_INJECTION = "sql_injection"
    XSS = "xss"
    INSECURE_DESERIALIZATION = "insecure_deserialization"
    PATH_TRAVERSAL = "path_traversal"
    SUBPROCESS_INJECTION = "subprocess_injection"
    WEAK_AUTH = "weak_auth"
    CORS_MISCONFIGURATION = "cors_misconfiguration"
    MISSING_HEADERS = "missing_headers"
    INSECURE_DOCKER = "insecure_docker"
    SENSITIVE_LOGGING = "sensitive_logging"
    DEPENDENCY_VULNERABILITY = "dependency_vulnerability"
    DANGEROUS_DEPENDENCY = "dangerous_dependency"
    CODE_QUALITY = "code_quality"
    COMPLEXITY = "complexity"
    MISSING_TESTS = "missing_tests"
    ERROR_HANDLING = "error_handling"
    TYPE_SAFETY = "type_safety"
    DOCUMENTATION = "documentation"


class FindingStatus(str, Enum):
    OPEN = "open"
    IN_REVIEW = "in_review"
    REMEDIATED = "remediated"
    DISMISSED = "dismissed"
    FALSE_POSITIVE = "false_positive"


class ScanType(str, Enum):
    FULL = "full"
    SECURITY_ONLY = "security_only"
    QUALITY_ONLY = "quality_only"
    DEPENDENCY_ONLY = "dependency_only"


class ScanStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class RemediationStatus(str, Enum):
    PROPOSED = "proposed"
    APPROVED = "approved"
    APPLIED = "applied"
    REJECTED = "rejected"


class SecurityFindingDoc(BaseModel):
    """Normalized finding representation produced by scanners or AI reviewer."""

    id: str = Field(description="Unique finding identifier")
    file_path: str = Field(description="Relative path of affected file")
    line_start: int | None = Field(default=None, description="Starting line number (1-indexed)")
    line_end: int | None = Field(default=None, description="Ending line number (1-indexed)")
    severity: SeverityLevel = Field(default=SeverityLevel.MEDIUM)
    confidence: ConfidenceLevel = Field(default=ConfidenceLevel.CONFIRMED)
    category: FindingCategory = Field(default=FindingCategory.CODE_QUALITY)
    title: str = Field(description="Short title of the finding")
    description: str = Field(description="Detailed explanation of the flaw or quality defect")
    evidence: str = Field(description="Redacted code snippet or evidence trigger")
    potential_impact: str = Field(description="Impact of the vulnerability or code defect")
    recommended_remediation: str = Field(description="Guidance on how to fix the issue")
    scanner_source: str = Field(default="static_analyzer", description="Scanner or agent that found this")
    status: FindingStatus = Field(default=FindingStatus.OPEN)
    metadata: dict[str, Any] = Field(default_factory=dict)


class DependencyAuditItem(BaseModel):
    """Scanned dependency record from requirements.txt, package.json, etc."""

    package_name: str
    current_version: str = Field(default="unknown")
    ecosystem: str = Field(default="pypi", description="pypi, npm, etc.")
    is_vulnerable: bool = False
    advisory_id: str | None = None
    severity: SeverityLevel = SeverityLevel.INFORMATIONAL
    advisory_summary: str = ""
    fixed_version: str | None = None
    recommended_action: str = "Keep up-to-date"


class CodeQualityMetrics(BaseModel):
    """Workspace-level code quality metrics and maintainability scores."""

    maintainability_index: float = Field(default=100.0, description="0 to 100 scale")
    cyclomatic_complexity_avg: float = Field(default=1.0)
    duplicated_blocks_count: int = Field(default=0)
    missing_tests_count: int = Field(default=0)
    documentation_coverage_pct: float = Field(default=100.0)
    type_safety_coverage_pct: float = Field(default=100.0)
    total_lines_of_code: int = Field(default=0)
    total_files_analyzed: int = Field(default=0)
    grade: str = Field(default="A", description="A, B, C, D, F")
    metrics_breakdown: dict[str, Any] = Field(default_factory=dict)


class RemediationProposalDoc(BaseModel):
    """Proposed patch and unified diff for an identified finding."""

    finding_id: str
    target_file: str
    original_code: str
    proposed_code: str
    diff_content: str
    original_hash: str = Field(description="SHA-256 of original file content")
    proposed_hash: str = Field(description="SHA-256 of proposed file content")
    explanation: str
    status: RemediationStatus = RemediationStatus.PROPOSED


class ScannerAvailabilityDoc(BaseModel):
    """Information on active scanners and capabilities."""

    scanner_id: str
    name: str
    version: str
    is_available: bool
    description: str
    supported_ecosystems: list[str] = Field(default_factory=list)


class SecurityScanSummary(BaseModel):
    """High-level summary of a security scan run."""

    scan_id: str
    project_id: str
    status: ScanStatus
    scan_type: ScanType
    total_findings: int = 0
    critical_count: int = 0
    high_count: int = 0
    medium_count: int = 0
    low_count: int = 0
    info_count: int = 0
    quality_score: float = 100.0
    duration_seconds: float = 0.0
    scanners_used: list[str] = Field(default_factory=list)

