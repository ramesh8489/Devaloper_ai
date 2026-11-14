"""Project test framework detection engine based on configuration files and workspace structure."""

from __future__ import annotations

import json
import logging
from typing import Any

from ai_engine.code_generation.workspace_manager import WorkspaceManager
from ai_engine.testing.contracts import TestFrameworkType

logger = logging.getLogger(__name__)


class FrameworkDetector:
    """Inspects workspace configuration files to identify testing frameworks without guessing."""

    @classmethod
    def detect_framework(cls, workspace: WorkspaceManager) -> tuple[TestFrameworkType, str, list[str], str]:
        """
        Detects framework, version hint, discovered config files, and detection notes.
        Returns (framework_type, version_hint, config_files, notes).
        """
        config_files: list[str] = []

        # 1. Inspect Python test frameworks
        # Check pytest config files
        has_pytest_ini = workspace.file_exists("pytest.ini")
        if has_pytest_ini:
            config_files.append("pytest.ini")

        has_conftest = workspace.file_exists("conftest.py") or workspace.file_exists("tests/conftest.py")
        if has_conftest:
            config_files.append("conftest.py")

        has_pyproject = workspace.file_exists("pyproject.toml")
        if has_pyproject:
            config_files.append("pyproject.toml")
            try:
                pyproj_content = workspace.read_file("pyproject.toml")
                if "[tool.pytest" in pyproj_content:
                    return (
                        TestFrameworkType.PYTEST,
                        "pytest",
                        config_files,
                        "Configured via [tool.pytest] in pyproject.toml.",
                    )
            except Exception:
                pass

        has_setup_cfg = workspace.file_exists("setup.cfg")
        if has_setup_cfg:
            config_files.append("setup.cfg")
            try:
                setup_content = workspace.read_file("setup.cfg")
                if "[tool:pytest]" in setup_content:
                    return (
                        TestFrameworkType.PYTEST,
                        "pytest",
                        config_files,
                        "Configured via [tool:pytest] in setup.cfg.",
                    )
            except Exception:
                pass

        if has_pytest_ini:
            return (
                TestFrameworkType.PYTEST,
                "pytest",
                config_files,
                "Configured via root pytest.ini configuration file.",
            )

        # 2. Inspect JavaScript / TypeScript frameworks
        has_vitest_config = (
            workspace.file_exists("vitest.config.ts")
            or workspace.file_exists("vitest.config.js")
            or workspace.file_exists("vitest.config.mjs")
        )
        if has_vitest_config:
            cfg = "vitest.config.ts" if workspace.file_exists("vitest.config.ts") else "vitest.config.js"
            config_files.append(cfg)
            return (
                TestFrameworkType.VITEST,
                "vitest",
                config_files,
                f"Configured via {cfg} file.",
            )

        has_jest_config = (
            workspace.file_exists("jest.config.js")
            or workspace.file_exists("jest.config.ts")
            or workspace.file_exists("jest.config.json")
        )
        if has_jest_config:
            cfg = "jest.config.js" if workspace.file_exists("jest.config.js") else "jest.config.json"
            config_files.append(cfg)
            return (
                TestFrameworkType.JEST,
                "jest",
                config_files,
                f"Configured via {cfg} file.",
            )

        # Check package.json scripts and dependencies
        if workspace.file_exists("package.json"):
            config_files.append("package.json")
            try:
                pkg_data = json.loads(workspace.read_file("package.json"))
                scripts = pkg_data.get("scripts", {})
                deps = {
                    **pkg_data.get("dependencies", {}),
                    **pkg_data.get("devDependencies", {}),
                }

                if "vitest" in deps or "vitest" in scripts.get("test", ""):
                    return (
                        TestFrameworkType.VITEST,
                        deps.get("vitest", "latest"),
                        config_files,
                        "Detected vitest dependency in package.json.",
                    )
                if "jest" in deps or "jest" in scripts.get("test", ""):
                    return (
                        TestFrameworkType.JEST,
                        deps.get("jest", "latest"),
                        config_files,
                        "Detected jest dependency in package.json.",
                    )
                if "test" in scripts:
                    return (
                        TestFrameworkType.NPM_TEST,
                        "npm",
                        config_files,
                        f"Detected npm test script: '{scripts['test']}'.",
                    )
            except Exception as exc:
                logger.warning("Failed to parse package.json: %s", exc)

        # 3. Fallback file structure scan
        # Check if python test files exist
        py_test_files = [
            f.path
            for f in workspace.list_files()
            if (f.path.startswith("tests/") or f.path.startswith("test/") or "test_" in f.path or "_test.py" in f.path)
            and f.path.endswith(".py")
        ]
        if py_test_files:
            # Check content of first test file to distinguish unittest vs pytest
            try:
                first_content = workspace.read_file(py_test_files[0])
                if "import unittest" in first_content and "class " in first_content and "TestCase" in first_content:
                    return (
                        TestFrameworkType.UNITTEST,
                        "unittest (standard library)",
                        config_files,
                        f"Detected Python unittest in test file '{py_test_files[0]}'.",
                    )
            except Exception:
                pass
            return (
                TestFrameworkType.PYTEST,
                "pytest",
                config_files,
                f"Detected Python test files ({len(py_test_files)} found); defaulting to pytest runner.",
            )

        # JS / TS test files check
        js_test_files = [
            f.path
            for f in workspace.list_files()
            if f.path.endswith(".test.ts")
            or f.path.endswith(".test.tsx")
            or f.path.endswith(".test.js")
            or f.path.endswith(".spec.ts")
            or f.path.endswith(".spec.js")
        ]
        if js_test_files:
            return (
                TestFrameworkType.VITEST,
                "vitest",
                config_files,
                f"Detected JavaScript/TypeScript test files ({len(js_test_files)} found); defaulting to vitest.",
            )

        return (
            TestFrameworkType.NONE,
            "",
            config_files,
            "No recognized testing framework or test files found in project workspace.",
        )

    @classmethod
    def get_default_command(
        cls,
        framework: TestFrameworkType,
        target_files: list[str] | None = None,
    ) -> list[str]:
        """Returns the safe command array for the framework."""
        if framework == TestFrameworkType.PYTEST:
            cmd = ["python", "-m", "pytest", "-v"]
            if target_files:
                cmd.extend(target_files)
            return cmd

        if framework == TestFrameworkType.UNITTEST:
            if target_files and len(target_files) == 1:
                return ["python", "-m", "unittest", "-v", target_files[0]]
            return ["python", "-m", "unittest", "discover", "-v", "-s", "tests"]

        if framework == TestFrameworkType.VITEST:
            cmd = ["npx", "vitest", "run"]
            if target_files:
                cmd.extend(target_files)
            return cmd

        if framework == TestFrameworkType.JEST:
            cmd = ["npx", "jest"]
            if target_files:
                cmd.extend(target_files)
            return cmd

        if framework == TestFrameworkType.NPM_TEST:
            return ["npm", "test"]

        # Default fallback
        return ["python", "-m", "pytest", "-v"]
