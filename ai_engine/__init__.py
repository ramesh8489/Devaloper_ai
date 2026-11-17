"""DevForge AI Engine — Independent multi-agent & LLM orchestration package."""

__version__ = "0.2.0"

from ai_engine.context.context_engine import (
    BuiltContext,
    ProjectContextEngine,
    ProjectContextInput,
    SelectedFileContext,
)
from ai_engine.intelligence.architecture_generator import (
    ArchitectureGenerator,
    ProjectArchitectureDoc,
)
from ai_engine.intelligence.development_planner import (
    DevelopmentPlanDoc,
    DevelopmentPlanner,
    PlanTaskItem,
)
from ai_engine.intelligence.requirements_analyzer import (
    ProjectRequirementsDoc,
    RequirementsAnalyzer,
    extract_json_object,
)
from ai_engine.orchestration import (
    ORCHESTRATION_STEPS,
    ConsolidatedWorkflowResult,
    MultiAgentOrchestrationEngine,
)
from ai_engine.providers.base import (
    AIExecutionMode,
    BaseLLMProvider,
    ChatMessage,
    CloudConsentRequiredError,
    GenerationRequest,
    GenerationResponse,
    HealthCheckResult,
    ModelInfo,
    ProviderConfig,
    ProviderError,
    ProviderNotConfiguredError,
    ProviderTimeoutError,
    ProviderType,
    RateLimitError,
    StreamChunk,
    UsageStats,
)
from ai_engine.providers.cloud_provider import CloudLLMProvider
from ai_engine.providers.ollama_provider import OllamaProvider
from ai_engine.router.model_router import ModelRouter, RouteCandidate, build_provider
from ai_engine.security import (
    AISecurityReviewer,
    CodeQualityMetrics,
    DependencyAuditItem,
    FindingCategory,
    FindingStatus,
    RemediationGenerator,
    RemediationProposalDoc,
    RemediationStatus,
    ScannerAvailabilityDoc,
    ScanStatus,
    ScanType,
    SecurityFindingDoc,
    SecurityScanEngine,
    SecurityScanSummary,
    SeverityLevel,
)
from ai_engine.vcs import (
    CheckpointInfo,
    CheckpointTrigger,
    GitCLI,
    GitCommitInfo,
    GitDiffEntry,
    GitRepoStatus,
    GitService,
    RollbackPreview,
    RollbackResult,
)

__all__ = [
    "AIExecutionMode",
    "ArchitectureGenerator",
    "BaseLLMProvider",
    "BuiltContext",
    "ChatMessage",
    "CheckpointInfo",
    "CheckpointTrigger",
    "CloudConsentRequiredError",
    "CloudLLMProvider",
    "DevelopmentPlanDoc",
    "DevelopmentPlanner",
    "GenerationRequest",
    "GenerationResponse",
    "GitCLI",
    "GitCommitInfo",
    "GitDiffEntry",
    "GitRepoStatus",
    "GitService",
    "HealthCheckResult",
    "ModelInfo",
    "ModelRouter",
    "MultiAgentOrchestrationEngine",
    "OllamaProvider",
    "ORCHESTRATION_STEPS",
    "PlanTaskItem",
    "ProjectArchitectureDoc",
    "ProjectContextEngine",
    "ProjectContextInput",
    "ProjectRequirementsDoc",
    "ProviderConfig",
    "ProviderError",
    "ProviderNotConfiguredError",
    "ProviderTimeoutError",
    "ProviderType",
    "RateLimitError",
    "RequirementsAnalyzer",
    "RollbackPreview",
    "RollbackResult",
    "RouteCandidate",
    "ScannerAvailabilityDoc",
    "ScanStatus",
    "ScanType",
    "SecurityFindingDoc",
    "SecurityScanEngine",
    "SecurityScanSummary",
    "SelectedFileContext",
    "SeverityLevel",
    "StreamChunk",
    "UsageStats",
    "build_provider",
    "extract_json_object",
]
