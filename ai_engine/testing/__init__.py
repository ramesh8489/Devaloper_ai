"""DevForge AI Phase 6: Automated Testing, Failure Analysis & AI-Powered Debugging Package."""

from ai_engine.testing.code_repairer import CodeRepairer
from ai_engine.testing.contracts import (
    DebuggingSessionStatus,
    FailureAnalysisResult,
    ParsedTestResults,
    ProposedFileChange,
    RepairProposalDoc,
    RepairProposalStatus,
    TestCaseResultItem,
    TestCaseStatus,
    TestFileInfo,
    TestFrameworkType,
    TestInventory,
    TestPlanDoc,
    TestRunStatus,
)
from ai_engine.testing.debugging_coordinator import (
    DEFAULT_MAX_REPAIR_ATTEMPTS,
    DebuggingCoordinator,
)
from ai_engine.testing.exceptions import (
    AnalysisError,
    FixApplicationBlockedError,
    FrameworkNotDetectedError,
    RepairLimitExceededError,
    TestExecutionError,
    TestingEngineError,
    UnsupportedFrameworkError,
)
from ai_engine.testing.failure_analyzer import FailureAnalyzer
from ai_engine.testing.framework_detector import FrameworkDetector
from ai_engine.testing.result_parser import TestResultParser
from ai_engine.testing.test_discovery import TestDiscoveryService
from ai_engine.testing.test_planner import TestPlanner

__all__ = [
    "AnalysisError",
    "CodeRepairer",
    "DEFAULT_MAX_REPAIR_ATTEMPTS",
    "DebuggingCoordinator",
    "DebuggingSessionStatus",
    "FailureAnalysisResult",
    "FailureAnalyzer",
    "FixApplicationBlockedError",
    "FrameworkDetector",
    "FrameworkNotDetectedError",
    "ParsedTestResults",
    "ProposedFileChange",
    "RepairLimitExceededError",
    "RepairProposalDoc",
    "RepairProposalStatus",
    "TestCaseResultItem",
    "TestCaseStatus",
    "TestDiscoveryService",
    "TestExecutionError",
    "TestFileInfo",
    "TestFrameworkType",
    "TestInventory",
    "TestPlanDoc",
    "TestPlanner",
    "TestResultParser",
    "TestRunStatus",
    "TestingEngineError",
    "UnsupportedFrameworkError",
]
