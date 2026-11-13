"""Project Context Engine for DevForge AI.

Assembles bounded, verified context from project metadata, configuration,
selected files, and prior architecture artifacts while enforcing privacy gates.
Optimized for resource-constrained local LLMs (1.5B model on 8GB RAM).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ai_engine.providers.base import (
    ChatMessage,
    CloudConsentRequiredError,
)


@dataclass
class SelectedFileContext:
    path: str
    content: str
    language: str = "plaintext"
    is_sensitive: bool = True


@dataclass
class ProjectContextInput:
    project_id: str
    name: str
    description: str = ""
    project_type: str = "fullstack_web"
    workspace_mode: str = "cloud"
    preferred_frontend: str = ""
    preferred_backend: str = ""
    database_engine: str = ""
    selected_files: list[SelectedFileContext] = field(default_factory=list)
    prior_requirements: dict | None = None
    prior_architecture: dict | None = None
    include_context: bool = True
    cloud_consent_granted: bool = False
    is_cloud_target: bool = False
    max_context_chars: int | None = None  # None uses engine default_char_budget (e.g. 12000)


@dataclass
class BuiltContext:
    system_prompt_addition: str
    context_sources: list[str]
    contains_private_code: bool
    context_character_count: int


class ProjectContextEngine:
    """Assembles safe and bounded project context for LLM prompt augmentation."""

    def __init__(self, default_char_budget: int = 12000) -> None:
        self.default_char_budget = default_char_budget

    def assemble_context(self, ctx_input: ProjectContextInput) -> BuiltContext:
        if not ctx_input.include_context:
            return BuiltContext(
                system_prompt_addition="",
                context_sources=[],
                contains_private_code=False,
                context_character_count=0,
            )

        sources: list[str] = []
        sections: list[str] = []
        contains_private_code = bool(ctx_input.selected_files)

        # 1. Project Overview & Stack Metadata
        metadata_lines = [
            f"Project: {ctx_input.name} ({ctx_input.project_type})",
            f"Workspace Mode: {ctx_input.workspace_mode}",
        ]
        if ctx_input.description:
            metadata_lines.append(f"Description: {ctx_input.description.strip()}")
        if ctx_input.preferred_frontend:
            metadata_lines.append(f"Frontend: {ctx_input.preferred_frontend}")
        if ctx_input.preferred_backend:
            metadata_lines.append(f"Backend: {ctx_input.preferred_backend}")
        if ctx_input.database_engine:
            metadata_lines.append(f"Database: {ctx_input.database_engine}")

        overview_section = "## Active Project Details\n" + "\n".join(metadata_lines)
        sections.append(overview_section)
        sources.append(f"Project Metadata ({ctx_input.name})")

        # 2. Prior Requirements / Architecture summary if available
        if ctx_input.prior_requirements:
            title = ctx_input.prior_requirements.get("project_title") or ctx_input.name
            req_summary = f"## Analyzed Requirements Summary ({title})\n"
            prob = ctx_input.prior_requirements.get("problem_statement")
            if prob:
                req_summary += f"Problem: {prob[:300]}\n"
            funcs = ctx_input.prior_requirements.get("functional_requirements")
            if isinstance(funcs, list) and funcs:
                req_summary += "Key Functional Requirements:\n" + "\n".join(f"- {f}" for f in funcs[:5])
            sections.append(req_summary)
            sources.append("Requirements Analysis Document")

        if ctx_input.prior_architecture:
            overview = ctx_input.prior_architecture.get("system_architecture_overview")
            if overview:
                arch_summary = f"## System Architecture Blueprint\n{overview[:500]}\n"
                sections.append(arch_summary)
                sources.append("System Architecture Document")

        # 3. Privacy Enforcement for Cloud Target
        if ctx_input.is_cloud_target and contains_private_code and not ctx_input.cloud_consent_granted:
            raise CloudConsentRequiredError(
                "Project context contains private files. Explicit cloud privacy consent "
                "is required before sending file contents to an external cloud model."
            )

        # 4. Selected Files (with individual and total character budgeting)
        char_budget = ctx_input.max_context_chars if ctx_input.max_context_chars is not None else self.default_char_budget
        current_len = sum(len(s) for s in sections)

        for file_item in ctx_input.selected_files:
            if current_len >= char_budget:
                sources.append(f"File skipped (character budget reached): {file_item.path}")
                continue

            remaining_budget = char_budget - current_len
            max_file_slice = min(2500, remaining_budget)
            truncated_content = file_item.content[:max_file_slice]
            is_truncated = len(file_item.content) > max_file_slice

            file_header = f"\n### File: {file_item.path} ({file_item.language})"
            if is_truncated:
                file_header += " [truncated for context budget]"
            file_block = f"{file_header}\n```\n{truncated_content}\n```"

            sections.append(file_block)
            current_len += len(file_block)
            sources.append(f"File: {file_item.path} ({len(truncated_content)} chars)")

        context_body = "\n\n".join(sections)
        wrapped_system_addition = (
            "\n\n--- DEVFORGE PROJECT CONTEXT ---\n"
            f"{context_body}\n"
            "--- END PROJECT CONTEXT ---\n"
            "Use the above project details and files when answering. Do not reveal private system secrets."
        )

        return BuiltContext(
            system_prompt_addition=wrapped_system_addition,
            context_sources=sources,
            contains_private_code=contains_private_code,
            context_character_count=len(context_body),
        )

    def augment_messages(
        self,
        messages: list[ChatMessage],
        ctx_input: ProjectContextInput,
    ) -> tuple[list[ChatMessage], BuiltContext]:
        """Augment chat messages with assembled project context."""
        built = self.assemble_context(ctx_input)
        if not built.system_prompt_addition:
            return messages, built

        augmented: list[ChatMessage] = []
        has_system = False
        for msg in messages:
            if msg.role == "system" and not has_system:
                augmented.append(
                    ChatMessage(
                        role="system",
                        content=msg.content + built.system_prompt_addition,
                    )
                )
                has_system = True
            else:
                augmented.append(msg)

        if not has_system:
            augmented.insert(
                0,
                ChatMessage(
                    role="system",
                    content=(
                        "You are DevForge AI, an expert software architect and engineering assistant. "
                        + built.system_prompt_addition
                    ),
                ),
            )

        return augmented, built
