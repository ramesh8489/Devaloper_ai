"""AI Security Reviewer integrating ModelRouter with strict privacy controls."""

from __future__ import annotations

import json
import logging
from typing import Any

from ai_engine.code_generation.workspace_manager import WorkspaceManager
from ai_engine.providers.base import (
    AIExecutionMode,
    ChatMessage,
    CloudConsentRequiredError,
    GenerationRequest,
    PrivacyInvariantError,
)
from ai_engine.router.model_router import ModelRouter
from ai_engine.security.contracts import (
    ConfidenceLevel,
    FindingCategory,
    FindingStatus,
    SecurityFindingDoc,
    SeverityLevel,
)
from ai_engine.security.permission_manager import SecurityBoundaryError

logger = logging.getLogger(__name__)


class AISecurityReviewer:
    """Performs deep contextual analysis of security findings using LLM while strictly respecting privacy."""

    def __init__(self, router: ModelRouter | None = None) -> None:
        self.router = router or ModelRouter()

    def review_finding_context(
        self,
        finding: SecurityFindingDoc,
        workspace: WorkspaceManager,
        execution_mode: AIExecutionMode = AIExecutionMode.LOCAL_ONLY,
        cloud_consent: bool = False,
    ) -> SecurityFindingDoc:
        """
        Enriches an existing finding with AI root-cause analysis and threat assessment.
        Enforces privacy mode and bounded context limits.
        """
        # Privacy check: If CLOUD_ONLY or cloud needed, verify cloud consent
        if execution_mode == AIExecutionMode.CLOUD_ONLY and not cloud_consent:
            raise CloudConsentRequiredError(
                "Cloud AI review requested but user has not granted explicit cloud code upload consent."
            )

        # Bounded context retrieval: extract max 30 lines surrounding the finding
        try:
            file_content = workspace.read_file(finding.file_path)
            lines = file_content.splitlines()

            start_line = max(1, (finding.line_start or 1) - 15)
            end_line = min(len(lines), (finding.line_end or finding.line_start or 1) + 15)

            context_snippet = "\n".join(
                f"{i}: {lines[i - 1]}" for i in range(start_line, end_line + 1)
            )
        except Exception:
            context_snippet = finding.evidence

        system_prompt = (
            "You are the DevForge AI Senior Application Security Reviewer.\n"
            "Analyze the detected security finding in its source code context.\n"
            "Distinguish verified facts from AI interpretation.\n"
            "Never invent vulnerability evidence. Base your response purely on the provided snippet.\n"
            "Respond ONLY with a valid JSON object matching this schema:\n"
            "{\n"
            '  "refined_title": "string",\n'
            '  "deep_explanation": "string",\n'
            '  "threat_scenario": "string",\n'
            '  "recommended_fix": "string",\n'
            '  "is_false_positive": false\n'
            "}"
        )

        user_prompt = (
            f"FILE: {finding.file_path}\n"
            f"CATEGORY: {finding.category.value}\n"
            f"SEVERITY: {finding.severity.value}\n"
            f"STATIC EVIDENCE: {finding.evidence}\n\n"
            f"BOUNDED CONTEXT (Lines {start_line if 'start_line' in locals() else 1}-{end_line if 'end_line' in locals() else 1}):\n"
            f"{context_snippet}\n"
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
            response = self.router.generate(request=req, mode=execution_mode)
            data = json.loads(response.content)

            if data.get("is_false_positive"):
                return finding.model_copy(
                    update={
                        "status": FindingStatus.FALSE_POSITIVE,
                        "confidence": ConfidenceLevel.TENTATIVE,
                        "description": f"[AI Reviewer] Flagged as potential false positive: {data.get('deep_explanation', '')}",
                    }
                )

            return finding.model_copy(
                update={
                    "title": data.get("refined_title", finding.title),
                    "description": f"{finding.description}\n\n[AI Deep Analysis]: {data.get('deep_explanation', '')}",
                    "potential_impact": data.get("threat_scenario", finding.potential_impact),
                    "recommended_remediation": data.get("recommended_fix", finding.recommended_remediation),
                    "confidence": ConfidenceLevel.HIGH,
                    "metadata": {
                        **finding.metadata,
                        "ai_reviewed": True,
                        "ai_provider": response.provider_id,
                        "model_used": response.model_id,
                    },
                }
            )
        except Exception as exc:
            logger.warning("AI Security Review could not complete: %s", exc)
            # Safe degradation: preserve original static finding intact
            return finding
