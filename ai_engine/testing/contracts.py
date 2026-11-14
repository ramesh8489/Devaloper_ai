"""Data contracts and Pydantic schemas for Phase 6 Testing and Debugging Engine."""

from __future__ import annotations

from enum import Enum
from typing import Any
from pydantic import BaseModel, Field


class TestFrameworkType(str, Enum):
    PYTEST = "pytest"
    UNITTEST = "unittest"
    VITEST = "vitest"
    JEST = "jest"
    NPM_TEST = "npm_test"
    UNSUPPORTED = "unsupported"
    NONE = "none"


class TestCaseStatus(str, Enum):
    PASSED = "passed"
    FAILED = "failed"
    SKIPPED = "skipped"
    ERROR = "error"


class TestRunStatus(str, Enum):
    QUEUED = "queued"
    PREPARING = "preparing"
    RUNNING = "running"
    ANALYZING = "analyzing"
    COMPLETED = "completed"
    FAILED = "failed"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"


class DebuggingSessionStatus(str, Enum):
    ACTIVE = "active"
    COMPLETED = "completed"
    EXHAUSTED = "exhausted"
    CANCELLED = "cancelled"


class RepairProposalStatus(str, Enum):
    PROPOSED = "proposed"
    APPROVED = "approved"
    REJECTED = "rejected"
    APPLIED = "applied"


class TestFileInfo(BaseModel):
    """Discovered test file descriptor."""

    path: str
    size_bytes: int = 0
    framework_hint: str = ""
    language: str = "python"


class TestInventory(BaseModel):
    """Structured test inventory discovered in project workspace."""

    detected_framework: TestFrameworkType
    framework_version: str = ""
    test_files: list[TestFileInfo] = Field(default_factory=list)
    config_files: list[str] = Field(default_factory=list)
    test_directories: list[str] = Field(default_factory=list)
    missing_configurations: list[str] = Field(default_factory=list)
    total_test_files: int = 0
    is_supported: bool = True
    detection_notes: str = ""


class TestPlanDoc(BaseModel):
    """AI-generated structured test plan."""

    project_name: str
    detected_framework: str
    test_files: list[str] = Field(default_factory=list)
    modules_to_test: list[str] = Field(default_factory=list)
    unit_test_targets: list[str] = Field(default_factory=list)
    integration_test_targets: list[str] = Field(default_factory=list)
    edge_cases: list[str] = Field(default_factory=list)
    suggested_execution_order: list[str] = Field(default_factory=list)
    required_dependencies: list[str] = Field(default_factory=list)
    known_limitations: list[str] = Field(default_factory=list)


class TestCaseResultItem(BaseModel):
    """Individual parsed test case outcome."""

    name: str
    class_name: str = ""
    file_path: str = ""
    line_number: int | None = None
    status: TestCaseStatus
    duration_ms: int = 0
    error_message: str = ""
    stack_trace: str = ""


class ParsedTestResults(BaseModel):
    """Aggregated parsed test results from container execution."""

    framework: TestFrameworkType
    total_tests: int = 0
    passed_tests: int = 0
    failed_tests: int = 0
    skipped_tests: int = 0
    error_count: int = 0
    duration_ms: int = 0
    test_cases: list[TestCaseResultItem] = Field(default_factory=list)
    raw_stdout: str = ""
    raw_stderr: str = ""
    exit_code: int = 0


class FailureAnalysisResult(BaseModel):
    """AI diagnostic analysis of a failed test case."""

    failure_summary: str
    root_cause_hypothesis: str
    relevant_source_file: str
    relevant_function_or_module: str = ""
    error_location: str = ""
    stack_trace_interpretation: str = ""
    suggested_correction: str = ""
    confidence_level: str = "medium"  # "high", "medium", "low"
    potential_side_effects: list[str] = Field(default_factory=list)
    supporting_evidence: list[str] = Field(default_factory=list)


class ProposedFileChange(BaseModel):
    """Single file modification or creation proposal."""

    path: str
    operation: str = "modify"  # "modify" or "create"
    content: str
    original_hash: str = ""
    proposed_hash: str = ""


class RepairProposalDoc(BaseModel):
    """Proposed bug fix ready for unified diff review and user approval."""

    proposal_number: int = 1
    explanation: str = ""
    changes: list[ProposedFileChange] = Field(default_factory=list)
    target_test_case: str = ""
