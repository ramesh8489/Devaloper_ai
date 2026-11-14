"""AI Failure Analysis service diagnosing test failures and extracting root-cause hypotheses."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from ai_engine.code_generation.workspace_manager import WorkspaceManager
from ai_engine.providers.base import (
    ChatMessage,
    GenerationRequest,
    GenerationResponse,
)
from ai_engine.router.model_router import ModelRouter
from ai_engine.testing.contracts import FailureAnalysisResult, TestCaseResultItem

logger = logging.getLogger(__name__)


class FailureAnalyzer:
    """Analyzes test failures using stack traces, error messages, and bounded source context."""

    def __init__(self, router: ModelRouter | None = None) -> None:
        self.router = router

    def analyze_failure(
        self,
        test_case: TestCaseResultItem,
        workspace: WorkspaceManager,
        model_id: str | None = None,
    ) -> FailureAnalysisResult:
        """Produces a structured diagnostic report conforming to FailureAnalysisResult."""
        # 1. Inspect stack trace to locate target source file and line
        raw_target = (test_case.file_path or "").replace("\\", "/")
        for prefix in ("/workspace/", "workspace/", "/app/", "./"):
            if raw_target.startswith(prefix):
                raw_target = raw_target[len(prefix):]
        if raw_target.startswith("/"):
            raw_target = raw_target.lstrip("/")

        target_file = raw_target
        error_line = test_case.line_number

        # Scan stack trace for relevant source files
        source_snippet = ""
        test_snippet = ""

        if test_case.stack_trace:
            matches = re.findall(r'File "([^"]+)", line (\d+)', test_case.stack_trace)
            for fpath, lnum in matches:
                norm = fpath.replace("\\", "/")
                for prefix in ("/workspace/", "workspace/", "/app/", "./"):
                    if norm.startswith(prefix):
                        norm = norm[len(prefix):]
                if norm.startswith("/"):
                    norm = norm.lstrip("/")
                if workspace.file_exists(norm):
                    # Prefer non-test implementation files
                    is_test_file = (
                        norm.startswith("tests/")
                        or norm.startswith("test_")
                        or norm.endswith("_test.py")
                        or ".test." in norm
                        or ".spec." in norm
                    )
                    if not is_test_file:
                        target_file = norm
                        error_line = int(lnum)
                        break
                    elif not target_file:
                        target_file = norm
                        error_line = int(lnum)

        # If target_file is still pointing to a test file, attempt to locate implementation file
        is_test = (
            target_file.startswith("tests/")
            or target_file.startswith("test_")
            or target_file.endswith("_test.py")
            or ".test." in target_file
            or ".spec." in target_file
        )
        if is_test:
            # Check for candidate in root e.g. tests/test_calc.py -> calc.py or api_calc.py
            base = target_file.split("/")[-1]
            cand1 = base.replace("test_", "")
            cand2 = base.replace("_test", "")
            if workspace.file_exists(cand1):
                target_file = cand1
            elif workspace.file_exists(cand2):
                target_file = cand2

        # If target file is still empty, find first source file in workspace
        if not target_file:
            ws_files = [f.path for f in workspace.list_files() if not f.path.startswith(".") and not f.path.startswith("tests/")]
            if ws_files:
                target_file = ws_files[0]

        # Read bounded snippet from target file
        if target_file and workspace.file_exists(target_file):
            try:
                full_text = workspace.read_file(target_file)
                lines = full_text.splitlines()
                if error_line and 1 <= error_line <= len(lines):
                    start = max(0, error_line - 15)
                    end = min(len(lines), error_line + 15)
                    source_snippet = "\n".join(f"{i+1}: {lines[i]}" for i in range(start, end))
                else:
                    source_snippet = "\n".join(f"{i+1}: {lines[i]}" for i in range(min(40, len(lines))))
            except Exception:
                pass

        # If router is absent, produce deterministic failure analysis
        if not self.router:
            return self._build_deterministic_analysis(test_case, target_file, error_line)

        # 2. Formulate bounded AI diagnostic prompt
        system_prompt = (
            "You are a Senior AI Debugging and Root-Cause Analysis Specialist.\n"
            "Analyze the provided test failure and stack trace.\n"
            "Distinguish strictly between confirmed facts (stack trace, assertion) and your AI hypothesis.\n"
            "Respond with ONLY a single valid JSON object strictly matching the required schema."
        )

        user_prompt = (
            f"TEST NAME: {test_case.name}\n"
            f"TEST FILE: {test_case.file_path}\n"
            f"ERROR MESSAGE: {test_case.error_message}\n"
            f"STACK TRACE:\n{test_case.stack_trace[:800]}\n\n"
            f"RELEVANT SOURCE FILE: {target_file} (approx line {error_line or 'unknown'})\n"
            f"SOURCE CONTEXT:\n{source_snippet[:1000]}\n\n"
            "Required JSON format:\n"
            "{\n"
            '  "failure_summary": "Concise summary of what failed",\n'
            '  "root_cause_hypothesis": "AI hypothesis explaining why the bug occurred",\n'
            f'  "relevant_source_file": "{target_file}",\n'
            '  "relevant_function_or_module": "Name of function or module where error originated",\n'
            f'  "error_location": "Line {error_line or 1} in {target_file}",\n'
            '  "stack_trace_interpretation": "Interpretation of the error trace",\n'
            '  "suggested_correction": "Plain text explanation of how to correct the bug",\n'
            '  "confidence_level": "high",\n'
            '  "potential_side_effects": ["Potential side effects of modifying this code"],\n'
            '  "supporting_evidence": ["Key facts from stack trace and source code supporting this analysis"]\n'
            "}"
        )

        try:
            req = GenerationRequest(
                messages=[
                    ChatMessage(role="system", content=system_prompt),
                    ChatMessage(role="user", content=user_prompt),
                ],
                model_id=model_id,
                temperature=0.1,
                max_tokens=1200,
            )
            response: GenerationResponse = self.router.generate(req)
            content = response.content.strip()

            if content.startswith("```"):
                content = content.split("\n", 1)[1]
            if content.endswith("```"):
                content = content.rsplit("\n", 1)[0]
            content = content.strip()
            if content.startswith("json"):
                content = content[4:].strip()

            data = json.loads(content)
            return FailureAnalysisResult(
                failure_summary=data.get("failure_summary") or f"Test '{test_case.name}' failed.",
                root_cause_hypothesis=data.get("root_cause_hypothesis") or test_case.error_message,
                relevant_source_file=data.get("relevant_source_file") or target_file,
                relevant_function_or_module=data.get("relevant_function_or_module") or "",
                error_location=data.get("error_location") or f"Line {error_line or 1}",
                stack_trace_interpretation=data.get("stack_trace_interpretation") or "Assertion failure.",
                suggested_correction=data.get("suggested_correction") or "Update logic to satisfy test assertions.",
                confidence_level=data.get("confidence_level") or "medium",
                potential_side_effects=data.get("potential_side_effects") or [],
                supporting_evidence=data.get("supporting_evidence") or [test_case.error_message],
            )
        except Exception as exc:
            logger.warning("AI failure analysis failed (%s); using deterministic baseline.", exc)
            return self._build_deterministic_analysis(test_case, target_file, error_line)

    def _build_deterministic_analysis(
        self,
        test_case: TestCaseResultItem,
        target_file: str,
        error_line: int | None,
    ) -> FailureAnalysisResult:
        summary = test_case.error_message or f"Test '{test_case.name}' failed."
        return FailureAnalysisResult(
            failure_summary=summary[:200],
            root_cause_hypothesis=f"Assertion failed in test '{test_case.name}': {test_case.error_message[:200]}",
            relevant_source_file=target_file,
            relevant_function_or_module=test_case.class_name or test_case.name,
            error_location=f"Line {error_line or 1} in {target_file}",
            stack_trace_interpretation=test_case.stack_trace[:300] if test_case.stack_trace else "Test failure.",
            suggested_correction="Inspect return values and ensure correct logic matches test expectations.",
            confidence_level="medium",
            potential_side_effects=["Ensure callers expecting original output are updated."],
            supporting_evidence=[test_case.error_message] if test_case.error_message else [],
        )
