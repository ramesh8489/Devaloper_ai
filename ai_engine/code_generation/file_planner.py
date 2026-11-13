"""AI File Planner that analyzes tasks and blueprints to produce structured file manifests."""

from __future__ import annotations

import json
import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Any

from ai_engine.code_generation.contracts import (
    FileManifest,
    FileOperation,
    FilePlanEntry,
)
from ai_engine.code_generation.exceptions import (
    DuplicatePathError,
    ManifestValidationError,
)
from ai_engine.code_generation.generation_context import GenerationContext
from ai_engine.code_generation.workspace_manager import WorkspaceManager
from ai_engine.providers.base import (
    ChatMessage,
    GenerationRequest,
)
from ai_engine.router.model_router import ModelRouter, RouteCandidate

logger = logging.getLogger(__name__)


def extract_json_block(raw_text: str) -> dict[str, Any] | None:
    """Extracts first valid JSON object from LLM response text."""
    if not raw_text:
        return None
    raw_cleaned = raw_text.strip()
    try:
        return json.loads(raw_cleaned)
    except json.JSONDecodeError:
        pass

    # Try code block extraction
    match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw_cleaned, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError:
            pass

    # Try outermost curly braces
    start = raw_cleaned.find("{")
    end = raw_cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        try:
            return json.loads(raw_cleaned[start : end + 1])
        except json.JSONDecodeError:
            pass

    return None


class FilePlanner:
    """Plans source file operations (CREATE/MODIFY) based on project blueprint and task."""

    def __init__(
        self,
        workspace: WorkspaceManager,
        router: ModelRouter | None = None,
        preferred_model_id: str = "qwen2.5-coder:1.5b",
    ) -> None:
        self.workspace = workspace
        self.router = router
        self.preferred_model_id = preferred_model_id

    def plan_files(self, context: GenerationContext) -> FileManifest:
        """Generates and validates a FileManifest for the given context."""
        manifest_id = f"manifest_{uuid.uuid4().hex[:12]}"

        raw_files: list[dict[str, Any]] = []

        # If router is available, attempt LLM-based planning
        if self.router and self.router.list_providers():
            prompt = context.build_file_planning_prompt()
            req = GenerationRequest(
                model_id=self.preferred_model_id,
                messages=[
                    ChatMessage(
                        role="system",
                        content="You are DevForge AI's expert software architect and file planner. Always output valid JSON only.",
                    ),
                    ChatMessage(role="user", content=prompt),
                ],
                temperature=0.2,
                max_tokens=1000,
            )
            candidates = [
                RouteCandidate(
                    provider_id=p.config.provider_id,
                    model_id=self.preferred_model_id,
                    is_local=p.config.is_local,
                )
                for p in self.router.list_providers()
            ]

            try:
                resp = self.router.route_and_generate(req, candidates)
                data = extract_json_block(resp.content)
                if data and isinstance(data.get("files"), list):
                    raw_files = data["files"]
            except Exception as exc:
                logger.warning("LLM file planning query failed, falling back to deterministic planning: %s", exc)

        # If LLM did not return files, generate deterministic plan based on task and stack
        if not raw_files:
            raw_files = self._generate_fallback_plan(context)

        # Validate and sanitize all planned file entries
        entries: list[FilePlanEntry] = []
        seen_paths: set[str] = set()

        for idx, item in enumerate(raw_files, start=1):
            path = str(item.get("path", "")).strip().replace("\\", "/")
            if not path:
                continue

            # Validate path against workspace security rules
            self.workspace.sanitize_and_resolve_path(path)

            if path in seen_paths:
                raise DuplicatePathError(f"Duplicate path in file manifest: '{path}'")
            seen_paths.add(path)

            # Determine whether file already exists on disk
            exists_on_disk = self.workspace.file_exists(path)
            op_str = str(item.get("operation", "")).lower()

            if exists_on_disk:
                operation = FileOperation.MODIFY
            else:
                operation = FileOperation.CREATE

            lang = item.get("language")
            if not lang:
                ext = path.split(".")[-1].lower() if "." in path else "plaintext"
                lang = {"py": "python", "ts": "typescript", "tsx": "typescript", "js": "javascript", "json": "json"}.get(ext, ext)

            entries.append(
                FilePlanEntry(
                    path=path,
                    operation=operation,
                    language=lang,
                    purpose=item.get("purpose", f"Implementation for {context.task_title}"),
                    related_task_id=context.task_id or context.task_title,
                    required_dependencies=item.get("required_dependencies", []),
                    relevant_existing_files=item.get("relevant_existing_files", []),
                    generation_priority=int(item.get("generation_priority", idx)),
                    expected_interfaces=item.get("expected_interfaces", []),
                    validation_requirements=item.get("validation_requirements", ["Valid syntax"]),
                )
            )

        if not entries:
            raise ManifestValidationError("File planning produced 0 valid file operations.")

        # Sort entries by generation priority
        entries.sort(key=lambda e: e.generation_priority)

        return FileManifest(
            manifest_id=manifest_id,
            project_id=context.project_id,
            workflow_id=context.workflow_id,
            task_id=context.task_id,
            files=entries,
            total_files=len(entries),
            created_at=datetime.now(timezone.utc).isoformat(),
        )

    def _generate_fallback_plan(self, context: GenerationContext) -> list[dict[str, Any]]:
        """Generates a sensible deterministic file plan when LLM is unavailable or for tests."""
        task_title_lower = context.task_title.lower()
        plan: list[dict[str, Any]] = []

        if "database" in task_title_lower or "model" in task_title_lower or "schema" in task_title_lower:
            plan.append(
                {
                    "path": "backend/models.py",
                    "operation": "create",
                    "language": "python",
                    "purpose": f"Database models and schema entities for {context.task_title}",
                    "generation_priority": 1,
                    "expected_interfaces": ["BaseModel", "Entity"],
                }
            )
        elif "frontend" in task_title_lower or "component" in task_title_lower or "ui" in task_title_lower:
            plan.append(
                {
                    "path": "frontend/src/components/TaskView.tsx",
                    "operation": "create",
                    "language": "typescript",
                    "purpose": f"React component for {context.task_title}",
                    "generation_priority": 1,
                    "expected_interfaces": ["TaskViewProps", "TaskView"],
                }
            )
        elif "api" in task_title_lower or "backend" in task_title_lower or "service" in task_title_lower:
            plan.append(
                {
                    "path": "backend/views.py",
                    "operation": "create",
                    "language": "python",
                    "purpose": f"REST API views and handlers for {context.task_title}",
                    "generation_priority": 1,
                    "expected_interfaces": ["APIView", "EndpointHandler"],
                }
            )
        else:
            # Generic source file
            plan.append(
                {
                    "path": "app/service.py",
                    "operation": "create",
                    "language": "python",
                    "purpose": f"Core business logic for {context.task_title}",
                    "generation_priority": 1,
                    "expected_interfaces": ["run_service"],
                }
            )

        return plan

