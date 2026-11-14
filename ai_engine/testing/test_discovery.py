"""Automated test discovery service scanning approved project workspace."""

from __future__ import annotations

import logging
from pathlib import PurePosixPath

from ai_engine.code_generation.workspace_manager import WorkspaceManager
from ai_engine.testing.contracts import (
    TestFileInfo,
    TestFrameworkType,
    TestInventory,
)
from ai_engine.testing.framework_detector import FrameworkDetector

logger = logging.getLogger(__name__)

MAX_DISCOVERED_FILES = 100


class TestDiscoveryService:
    """Discovers test suites, test files, directories, and configurations in project workspaces."""

    def __init__(self, workspace: WorkspaceManager) -> None:
        self.workspace = workspace

    def discover(self) -> TestInventory:
        """Performs a structured scan of project test files and configurations."""
        framework, version, config_files, notes = FrameworkDetector.detect_framework(self.workspace)

        scanned_files = self.workspace.list_files()
        test_files: list[TestFileInfo] = []
        test_dirs: set[str] = set()

        for f in scanned_files:
            rel_path = f.path.replace("\\", "/").lower()
            pure = PurePosixPath(rel_path)

            # Skip build/dist and internal
            if any(p in ("node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".devforge") for p in pure.parts):
                continue

            # Identify test files
            filename = pure.name
            is_test_file = False
            lang = "python"
            hint = ""

            if filename.endswith(".py"):
                if filename.startswith("test_") or filename.endswith("_test.py") or "tests" in pure.parts or "test" in pure.parts:
                    if filename != "conftest.py":
                        is_test_file = True
                        lang = "python"
                        hint = "pytest/unittest"

            elif (
                filename.endswith(".test.ts")
                or filename.endswith(".test.tsx")
                or filename.endswith(".test.js")
                or filename.endswith(".test.jsx")
                or filename.endswith(".spec.ts")
                or filename.endswith(".spec.js")
            ):
                is_test_file = True
                lang = "typescript" if filename.endswith((".ts", ".tsx")) else "javascript"
                hint = "vitest/jest"

            if is_test_file:
                test_files.append(
                    TestFileInfo(
                        path=f.path,
                        size_bytes=f.size_bytes,
                        framework_hint=hint,
                        language=lang,
                    )
                )
                if len(pure.parts) > 1:
                    test_dirs.add(pure.parts[0])

                if len(test_files) >= MAX_DISCOVERED_FILES:
                    break

        missing_configs: list[str] = []
        if framework in (TestFrameworkType.NONE, TestFrameworkType.UNSUPPORTED):
            if test_files:
                missing_configs.append("No explicit test framework configuration file (pytest.ini / vitest.config.ts) found.")
            else:
                missing_configs.append("No automated test files or directories found in workspace.")

        return TestInventory(
            detected_framework=framework,
            framework_version=version,
            test_files=test_files,
            config_files=config_files,
            test_directories=sorted(test_dirs),
            missing_configurations=missing_configs,
            total_test_files=len(test_files),
            is_supported=(framework not in (TestFrameworkType.UNSUPPORTED, TestFrameworkType.NONE)),
            detection_notes=notes,
        )
