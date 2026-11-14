"""AI-assisted controlled code repair engine generating proposed bug fixes and unified diffs."""

from __future__ import annotations

import json
import logging
from typing import Any

from ai_engine.code_generation.contracts import FileOperation
from ai_engine.code_generation.diff_engine import DiffEngine
from ai_engine.code_generation.file_validator import FileValidator
from ai_engine.code_generation.workspace_manager import WorkspaceManager, compute_sha256
from ai_engine.providers.base import (
    ChatMessage,
    GenerationRequest,
    GenerationResponse,
)
from ai_engine.router.model_router import ModelRouter
from ai_engine.testing.contracts import (
    FailureAnalysisResult,
    ProposedFileChange,
    RepairProposalDoc,
)
from ai_engine.testing.exceptions import AnalysisError

logger = logging.getLogger(__name__)


class CodeRepairer:
    """Generates targeted source code repairs for failing tests and binds proposals to diffs and hashes."""

    def __init__(self, router: ModelRouter | None = None) -> None:
        self.router = router

    def generate_repair_proposal(
        self,
        analysis: FailureAnalysisResult,
        workspace: WorkspaceManager,
        proposal_number: int = 1,
        target_test_case: str = "",
        model_id: str | None = None,
    ) -> tuple[RepairProposalDoc, list[dict[str, Any]]]:
        """
        Generates a repair proposal and unified diffs.
        Returns (RepairProposalDoc, list_of_diff_dicts).
        Does NOT apply changes to disk. Explicit user approval is mandatory.
        """
        target_path = analysis.relevant_source_file
        if not target_path or not workspace.file_exists(target_path):
            raise FileNotFoundError(f"Target file for repair '{target_path}' not found in workspace.")

        original_content = workspace.read_file(target_path)
        original_hash = compute_sha256(original_content)

        # 1. Ask model for corrected code
        explanation = f"Fixing {analysis.failure_summary}"
        proposed_content = original_content

        if self.router:
            system_prompt = (
                "You are an expert Autonomous Code Repair Specialist.\n"
                "Your objective is to fix a bug in a source code file to resolve a failing test.\n"
                "Generate the complete, corrected file content.\n"
                "Do NOT introduce unnecessary refactorings or break existing interfaces.\n"
                "Respond with ONLY a single valid JSON object strictly matching the required schema."
            )

            user_prompt = (
                f"TARGET FILE: {target_path}\n"
                f"FAILURE SUMMARY: {analysis.failure_summary}\n"
                f"ROOT CAUSE: {analysis.root_cause_hypothesis}\n"
                f"SUGGESTED CORRECTION: {analysis.suggested_correction}\n\n"
                f"CURRENT FILE CONTENT:\n```\n{original_content[:4000]}\n```\n\n"
                "Respond with this EXACT JSON structure:\n"
                "{\n"
                '  "explanation": "Brief explanation of the code changes made",\n'
                f'  "path": "{target_path}",\n'
                '  "content": "Full complete corrected file content as a string"\n'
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
                    max_tokens=2500,
                )
                resp: GenerationResponse = self.router.generate(req)
                raw = resp.content.strip()

                if raw.startswith("```"):
                    raw = raw.split("\n", 1)[1]
                if raw.endswith("```"):
                    raw = raw.rsplit("\n", 1)[0]
                raw = raw.strip()
                if raw.startswith("json"):
                    raw = raw[4:].strip()

                data = json.loads(raw)
                explanation = data.get("explanation") or explanation
                if data.get("content"):
                    proposed_content = data["content"]
            except Exception as exc:
                logger.warning("AI code repair generation failed (%s). Generating fallback comment proposal.", exc)
                explanation += f" (Model generation notice: {exc})"

        # 2. Security validation of proposed file
        workspace.sanitize_and_resolve_path(target_path)
        ext = target_path.split(".")[-1].lower() if "." in target_path else "txt"
        valid, errors = FileValidator.validate_content(target_path, proposed_content, ext)
        if not valid:
            logger.warning("CodeRepairer validation warnings for %s: %s", target_path, errors)

        proposed_hash = compute_sha256(proposed_content)

        # 3. Generate unified diff
        diff_res = DiffEngine.generate_diff(
            path=target_path,
            operation=FileOperation.MODIFY,
            original_content=original_content,
            generated_content=proposed_content,
        )

        proposal = RepairProposalDoc(
            proposal_number=proposal_number,
            explanation=explanation,
            changes=[
                ProposedFileChange(
                    path=target_path,
                    operation="modify",
                    content=proposed_content,
                    original_hash=original_hash,
                    proposed_hash=proposed_hash,
                )
            ],
            target_test_case=target_test_case,
        )

        diffs = [diff_res.model_dump()]
        return proposal, diffs
