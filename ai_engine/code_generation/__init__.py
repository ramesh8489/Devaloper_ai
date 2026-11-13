"""Phase 4 Autonomous Code Generation & Workspace File Modification package."""

from ai_engine.code_generation.code_generator import CodeGenerator
from ai_engine.code_generation.contracts import (
    ApprovalDecision,
    ApprovalRecord,
    DiffResult,
    FileApplicationResult,
    FileManifest,
    FileOperation,
    FilePlanEntry,
    GeneratedFileResult,
    GenerationSessionStatus,
    WorkspaceFileScan,
)
from ai_engine.code_generation.diff_engine import DiffEngine
from ai_engine.code_generation.exceptions import (
    ApprovalRequiredError,
    CodeGenerationError,
    CompensationError,
    DuplicatePathError,
    FileApplicationError,
    FileSizeLimitExceededError,
    InvalidDiffError,
    ManifestValidationError,
    PathTraversalError,
    SecretFileProtectedError,
    StaleFileHashError,
    UnsupportedFileTypeError,
    WorkspaceBoundaryError,
)
from ai_engine.code_generation.file_planner import FilePlanner
from ai_engine.code_generation.file_validator import FileValidator
from ai_engine.code_generation.generation_context import GenerationContext
from ai_engine.code_generation.generation_engine import GenerationEngine
from ai_engine.code_generation.patch_applier import PatchApplier
from ai_engine.code_generation.workspace_manager import WorkspaceManager

__all__ = [
    "ApprovalDecision",
    "ApprovalRecord",
    "ApprovalRequiredError",
    "CodeGenerationError",
    "CodeGenerator",
    "CompensationError",
    "DiffEngine",
    "DiffResult",
    "DuplicatePathError",
    "FileApplicationError",
    "FileApplicationResult",
    "FileManifest",
    "FileOperation",
    "FilePlanEntry",
    "FilePlanner",
    "FileSizeLimitExceededError",
    "FileValidator",
    "GeneratedFileResult",
    "GenerationContext",
    "GenerationEngine",
    "GenerationSessionStatus",
    "InvalidDiffError",
    "ManifestValidationError",
    "PatchApplier",
    "PathTraversalError",
    "SecretFileProtectedError",
    "StaleFileHashError",
    "UnsupportedFileTypeError",
    "WorkspaceBoundaryError",
    "WorkspaceFileScan",
    "WorkspaceManager",
]
