"""Pydantic data models and contracts for DevForge AI Version Control & Checkpoint Subsystem."""

from __future__ import annotations

from enum import Enum
from typing import Any
from pydantic import BaseModel, Field


class CheckpointTrigger(str, Enum):
    """Reason / source that triggered checkpoint creation."""

    MANUAL = "manual"
    PRE_CODEGEN = "pre_codegen"
    PRE_REPAIR = "pre_repair"
    PRE_ROLLBACK = "pre_rollback"


class FileChangeType(str, Enum):
    """Type of file modification relative to git tree."""

    ADDED = "added"
    MODIFIED = "modified"
    DELETED = "deleted"
    RENAMED = "renamed"
    UNTRACKED = "untracked"


class GitRepoStatus(BaseModel):
    """High-level repository working tree and HEAD status."""

    is_git_repo: bool = True
    branch: str = "main"
    head_commit: str | None = None
    head_commit_short: str | None = None
    head_commit_message: str | None = None
    is_clean: bool = True
    staged_files: list[str] = Field(default_factory=list)
    unstaged_files: list[str] = Field(default_factory=list)
    untracked_files: list[str] = Field(default_factory=list)
    total_commits: int = 0


class GitCommitInfo(BaseModel):
    """Detailed metadata for an individual Git commit."""

    commit_hash: str
    short_hash: str
    author_name: str
    author_email: str
    timestamp: str
    message: str
    parent_hashes: list[str] = Field(default_factory=list)


class GitDiffEntry(BaseModel):
    """Granular file-level diff entry."""

    file_path: str
    old_path: str | None = None
    change_type: FileChangeType = FileChangeType.MODIFIED
    diff_content: str = ""
    additions: int = 0
    deletions: int = 0


class CheckpointInfo(BaseModel):
    """Structured checkpoint metadata."""

    checkpoint_id: str
    project_id: str
    commit_hash: str
    short_hash: str
    tag_name: str
    trigger_reason: CheckpointTrigger
    message: str
    created_at: str
    user_id: str
    associated_id: str | None = None
    affected_files: list[str] = Field(default_factory=list)


class RollbackPreview(BaseModel):
    """Pre-flight preview of rolling back to a target checkpoint."""

    target_checkpoint_id: str
    target_commit: str
    target_commit_short: str
    target_commit_message: str
    current_commit: str
    current_commit_short: str
    affected_files: list[str] = Field(default_factory=list)
    diffs: list[GitDiffEntry] = Field(default_factory=list)
    has_uncommitted_changes: bool = False
    safe_to_rollback: bool = True
    warning_message: str = ""


class RollbackResult(BaseModel):
    """Outcome of an approved rollback operation."""

    success: bool
    target_commit: str
    new_commit: str
    safety_checkpoint_id: str
    affected_files: list[str] = Field(default_factory=list)
    message: str

