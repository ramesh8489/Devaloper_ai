"""Generates content-hash bound remediation proposals with unified diffs for security findings."""

from __future__ import annotations

import difflib
import hashlib
import json
import logging
import re
from typing import Any

from ai_engine.code_generation.workspace_manager import WorkspaceManager
from ai_engine.providers.base import (
    AIExecutionMode,
    ChatMessage,
    GenerationRequest,
)
from ai_engine.router.model_router import ModelRouter
from ai_engine.security.contracts import (
    FindingCategory,
    RemediationProposalDoc,
    RemediationStatus,
    SecurityFindingDoc,
)

logger = logging.getLogger(__name__)


def compute_sha256(content: str) -> str:
    """Computes SHA-256 hash of a string."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


class RemediationGenerator:
    """Produces verified remediation patches and diffs for security findings."""

    def __init__(self, router: ModelRouter | None = None) -> None:
        self.router = router or ModelRouter()

    def generate_proposal(
        self,
        finding: SecurityFindingDoc,
        workspace: WorkspaceManager,
        execution_mode: AIExecutionMode = AIExecutionMode.LOCAL_ONLY,
        cloud_consent: bool = False,
    ) -> RemediationProposalDoc:
        """
        Generates a proposed patch for a security finding.
        Uses deterministic pattern templates when possible, or AI for complex context.
        """
        original_content = workspace.read_file(finding.file_path)
        original_hash = compute_sha256(original_content)

        proposed_content = self._try_rule_based_fix(finding, original_content)
        explanation = ""

        if proposed_content is None:
            # Fall back to AI-assisted patch generation
            proposed_content, explanation = self._generate_ai_patch(
                finding, original_content, execution_mode, cloud_consent
            )
        else:
            explanation = f"Automated deterministic remediation applied for {finding.category.value}."

        proposed_hash = compute_sha256(proposed_content)

        # Generate unified diff
        diff_lines = list(
            difflib.unified_diff(
                original_content.splitlines(keepends=True),
                proposed_content.splitlines(keepends=True),
                fromfile=f"a/{finding.file_path}",
                tofile=f"b/{finding.file_path}",
            )
        )
        diff_content = "".join(diff_lines)

        return RemediationProposalDoc(
            finding_id=finding.id,
            target_file=finding.file_path,
            original_code=original_content,
            proposed_code=proposed_content,
            diff_content=diff_content,
            original_hash=original_hash,
            proposed_hash=proposed_hash,
            explanation=explanation,
            status=RemediationStatus.PROPOSED,
        )

    def _try_rule_based_fix(self, finding: SecurityFindingDoc, content: str) -> str | None:
        """Applies exact deterministic code transformations for standard flaws."""
        lines = content.splitlines(keepends=True)
        lineno = finding.line_start

        # 1. Subprocess shell=True -> shell=False
        if finding.category == FindingCategory.SUBPROCESS_INJECTION and "shell=True" in content:
            fixed = re.sub(r"shell\s*=\s*True", "shell=False", content)
            if fixed != content:
                return fixed

        # 2. yaml.load without SafeLoader
        if finding.category == FindingCategory.INSECURE_DESERIALIZATION and "yaml.load(" in content:
            fixed = re.sub(r"yaml\.load\(([^,\)]+)\)", r"yaml.safe_load(\1)", content)
            if fixed != content:
                return fixed

        # 3. Dockerfile missing USER
        if finding.category == FindingCategory.INSECURE_DOCKER and (
            "Dockerfile" in finding.file_path or finding.file_path.endswith(".dockerfile")
        ):
            if "USER" not in content:
                return content.rstrip() + "\n\n# Non-root user added for security\nRUN useradd -m -u 1000 appuser\nUSER appuser\n"

        # 4. Insecure CORS
        if finding.category == FindingCategory.CORS_MISCONFIGURATION and "origin: true" in content:
            fixed = re.sub(r"origin\s*:\s*true", "origin: false", content)
            if fixed != content:
                return fixed

        # 5. Bare except: -> except Exception as exc: logger.error(...)
        if finding.category == FindingCategory.ERROR_HANDLING and lineno and lineno <= len(lines):
            target_line = lines[lineno - 1]
            if target_line.strip() == "except:":
                indent = target_line[: len(target_line) - len(target_line.lstrip())]
                lines[lineno - 1] = f"{indent}except Exception as exc:\n{indent}    import logging; logging.getLogger(__name__).warning('Handled error: %s', exc)\n"
                return "".join(lines)

        return None

    def _generate_ai_patch(
        self,
        finding: SecurityFindingDoc,
        content: str,
        execution_mode: AIExecutionMode,
        cloud_consent: bool,
    ) -> tuple[str, str]:
        """Uses LLM router to generate a targeted remediation patch."""
        system_prompt = (
            "You are the DevForge AI Remediation Engineer.\n"
            "Given a security finding and the complete source file, provide the corrected full file content.\n"
            "Fix ONLY the specified security issue without altering unrelated logic or formatting.\n"
            "Respond ONLY with a valid JSON object in this format:\n"
            "{\n"
            '  "explanation": "string",\n'
            '  "corrected_file_content": "string"\n'
            "}"
        )

        user_prompt = (
            f"FILE: {finding.file_path}\n"
            f"FINDING: {finding.title}\n"
            f"CATEGORY: {finding.category.value}\n"
            f"SEVERITY: {finding.severity.value}\n"
            f"EVIDENCE: {finding.evidence}\n"
            f"REMEDIATION ADVICE: {finding.recommended_remediation}\n\n"
            f"CURRENT FILE CONTENT:\n{content}\n"
        )

        req = GenerationRequest(
            model_id="",
            messages=[
                ChatMessage(role="system", content=system_prompt),
                ChatMessage(role="user", content=user_prompt),
            ],
            contains_private_code=True,
            cloud_consent_granted=cloud_consent,
            temperature=0.1,
        )

        try:
            resp = self.router.generate(request=req, mode=execution_mode)
            data = json.loads(resp.content)
            corrected = data.get("corrected_file_content", content)
            explanation = data.get("explanation", "AI-generated remediation patch.")
            return corrected, explanation
        except Exception as exc:
            logger.warning("AI patch generation failed: %s", exc)
            return content, f"Remediation generation failed: {exc}"
