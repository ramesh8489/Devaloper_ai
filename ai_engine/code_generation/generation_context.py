"""Context builder and bounded prompt constructor for code generation."""

from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field

from ai_engine.code_generation.contracts import FilePlanEntry, WorkspaceFileScan


class GenerationContext(BaseModel):
    """Encapsulates project blueprint, task instructions, and existing workspace state."""

    project_id: str
    project_name: str
    preferred_frontend: str = "React + TypeScript + Vite"
    preferred_backend: str = "Django + DRF"
    database_engine: str = "PostgreSQL"
    workflow_id: str = ""
    task_id: str = ""
    task_title: str = ""
    task_instructions: str = ""
    task_expected_output: str = ""
    user_instructions: str = ""
    blueprint_summary: dict[str, Any] = Field(default_factory=dict)
    existing_files: list[WorkspaceFileScan] = Field(default_factory=list)

    def get_existing_paths(self) -> set[str]:
        return {f.path for f in self.existing_files}

    def build_file_planning_prompt(self) -> str:
        """Constructs a bounded prompt asking for a structured file manifest."""
        existing_list = [f.path for f in self.existing_files[:20]]
        existing_str = ", ".join(existing_list) if existing_list else "(None, brand new workspace)"

        task_desc = f"Task: {self.task_title}\nInstructions: {self.task_instructions}"
        if self.user_instructions:
            task_desc += f"\nUser Additional Notes: {self.user_instructions}"

        # Extract relevant hints from blueprint if present
        entities = self.blueprint_summary.get("database_design", {}).get("entities", [])
        entity_names = [e.get("name") for e in entities if isinstance(e, dict)][:5]
        endpoints = self.blueprint_summary.get("backend_plan", {}).get("api_endpoints", [])
        endpoint_paths = [ep.get("path") for ep in endpoints if isinstance(ep, dict)][:5]

        hints = []
        if entity_names:
            hints.append(f"Database entities: {', '.join(entity_names)}")
        if endpoint_paths:
            hints.append(f"Target endpoints: {', '.join(endpoint_paths)}")
        hints_str = "\n".join(hints) if hints else "Follow standard idiomatic conventions."

        prompt = f"""You are DevForge AI's Senior Autonomous File Planner.
Plan the precise files that must be created or modified for the task below.

Project: {self.project_name}
Frontend Stack: {self.preferred_frontend}
Backend Stack: {self.preferred_backend}
Database: {self.database_engine}

{task_desc}

Relevant Architecture Context:
{hints_str}

Existing Files in Workspace:
{existing_str}

RULES:
1. Return ONLY a valid JSON object matching the schema below.
2. If an existing file should be modified, set operation="modify".
3. If the file does not exist, set operation="create".
4. Do NOT use absolute paths or '..' in paths.
5. Limit to 1 to 4 necessary files for this task.

Expected JSON format:
{{
  "files": [
    {{
      "path": "backend/models.py",
      "operation": "create",
      "language": "python",
      "purpose": "Define core entities",
      "generation_priority": 1,
      "expected_interfaces": ["User", "Profile"],
      "validation_requirements": ["Valid Python syntax"]
    }}
  ]
}}
"""
        return prompt.strip()

    def build_code_generation_prompt(
        self,
        entry: FilePlanEntry,
        existing_content: str = "",
    ) -> str:
        """Constructs a focused prompt for generating or modifying a single file."""
        is_modify = entry.operation.value == "modify" and bool(existing_content)

        context_lines = [
            f"Project: {self.project_name}",
            f"File to {'MODIFY' if is_modify else 'CREATE'}: {entry.path}",
            f"Language: {entry.language}",
            f"Purpose: {entry.purpose}",
            f"Expected Interfaces: {', '.join(entry.expected_interfaces) if entry.expected_interfaces else 'Complete functional implementation'}",
            f"Task: {self.task_title}",
        ]
        if self.user_instructions:
            context_lines.append(f"User Instructions: {self.user_instructions}")

        if is_modify:
            context_lines.append(
                f"\nCURRENT EXISTING FILE CONTENT:\n```\n{existing_content[:4000]}\n```\n"
                "INSTRUCTION FOR MODIFICATION:\n"
                "- Preserve all existing unrelated functions, classes, and logic.\n"
                "- Update or add the required classes/functions smoothly.\n"
                "- Return the COMPLETE updated file content (do not return diffs or placeholders).\n"
            )
        else:
            context_lines.append(
                "\nINSTRUCTION FOR CREATION:\n"
                "- Generate the COMPLETE, functional source code for this new file.\n"
                "- Include all necessary imports, type annotations, and error handling.\n"
                "- Do NOT leave placeholder stubs like 'TODO: implement' or empty functions.\n"
            )

        context_lines.append(
            "\nOUTPUT FORMAT:\n"
            "Return the pure source code directly, optionally inside a single markdown code block.\n"
            "Do NOT include conversational explanations."
        )

        return "\n".join(context_lines)

