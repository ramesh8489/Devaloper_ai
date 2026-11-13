"""Contracts and Pydantic schemas for Phase 4 Autonomous Code Generation."""

from __future__ import annotations

from enum import Enum
from typing import Any
from pydantic import BaseModel, Field


class FileOperation(str, Enum):
    CREATE = "create"
    MODIFY = "modify"


class GenerationSessionStatus(str, Enum):
    PENDING = "pending"
    GENERATING = "generating"
    GENERATED = "generated"
    VALIDATING = "validating"
    READY_FOR_REVIEW = "ready_for_review"
    APPROVED = "approved"
    APPLYING = "applying"
    APPLIED = "applied"
    FAILED = "failed"
    CANCELLED = "cancelled"
    REJECTED = "rejected"


class ApprovalDecision(str, Enum):
    APPROVED = "approved"
    REJECTED = "rejected"


class FilePlanEntry(BaseModel):
    """Manifest entry representing a single planned file to create or modify."""

    path: str = Field(..., description="Relative file path inside project workspace.")
    operation: FileOperation = Field(
        default=FileOperation.CREATE,
        description="Whether to create a new file or modify an existing one.",
    )
    language: str = Field(default="plaintext", description="Programming or markup language.")
    purpose: str = Field(default="", description="Concise description of the file's responsibility.")
    related_task_id: str = Field(default="", description="ID or title of associated development task.")
    required_dependencies: list[str] = Field(
        default_factory=list,
        description="List of file paths or modules this file depends upon.",
    )
    relevant_existing_files: list[str] = Field(
        default_factory=list,
        description="Existing files to reference as context during generation.",
    )
    generation_priority: int = Field(
        default=1,
        description="Generation order priority (lower numbers generated earlier).",
    )
    expected_interfaces: list[str] = Field(
        default_factory=list,
        description="Key classes, functions, or exports expected in this file.",
    )
    validation_requirements: list[str] = Field(
        default_factory=list,
        description="Static validation criteria (e.g. valid AST, export required).",
    )


class FileManifest(BaseModel):
    """Collection of planned file operations produced by the File Planner."""

    manifest_id: str = Field(..., description="Unique manifest identifier.")
    project_id: str = Field(..., description="Target project ID.")
    workflow_id: str = Field(default="", description="Associated orchestration workflow ID if any.")
    task_id: str = Field(default="", description="Associated development task ID if any.")
    files: list[FilePlanEntry] = Field(
        default_factory=list,
        description="Ordered list of files to generate or modify.",
    )
    total_files: int = Field(default=0)
    created_at: str = Field(default="")


class GeneratedFileResult(BaseModel):
    """Output of a single file generation step including staging metadata."""

    path: str
    operation: FileOperation
    language: str
    content: str
    original_content: str = ""
    original_hash: str = ""
    generated_hash: str = ""
    diff_content: str = ""
    added_lines: int = 0
    removed_lines: int = 0
    is_valid: bool = True
    validation_errors: list[str] = Field(default_factory=list)
    error_message: str | None = None


class DiffResult(BaseModel):
    """Unified diff details comparing original and generated content."""

    path: str
    operation: FileOperation
    unified_diff: str
    added_lines_count: int = 0
    removed_lines_count: int = 0
    original_hash: str = ""
    generated_hash: str = ""


class ApprovalRecord(BaseModel):
    """Cryptographically bound user approval record tied to exact content hashes."""

    generation_id: str
    approved_by: str
    approved_at: str
    file_hashes: dict[str, str] = Field(
        default_factory=dict,
        description="Map of relative file paths to exact approved SHA-256 hashes.",
    )
    decision: ApprovalDecision = ApprovalDecision.APPROVED
    decision_notes: str = ""


class FileApplicationResult(BaseModel):
    """Outcome of applying approved file changes to the managed workspace."""

    applied_files: list[str] = Field(default_factory=list)
    failed_files: list[str] = Field(default_factory=list)
    compensation_applied: bool = False
    error_message: str | None = None


class WorkspaceFileScan(BaseModel):
    """Metadata describing an existing file within the managed workspace."""

    path: str
    size_bytes: int = 0
    checksum_sha256: str = ""
    language: str = "plaintext"

