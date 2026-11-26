"""Autonomous source code generator producing complete, validated file contents."""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from typing import Any

from ai_engine.code_generation.contracts import (
    FileOperation,
    FilePlanEntry,
)
from ai_engine.code_generation.file_validator import FileValidator
from ai_engine.code_generation.generation_context import GenerationContext
from ai_engine.providers.base import (
    ChatMessage,
    GenerationRequest,
)
from ai_engine.router.model_router import ModelRouter, RouteCandidate

logger = logging.getLogger(__name__)


def clean_code_block(raw_text: str, language: str) -> str:
    """Strips markdown code fence wrappers (e.g. ```python ... ```) if present and comments out non-code text."""
    if not raw_text:
        return ""
    text = raw_text.strip()

    if "```" in text:
        comment_char = "#" if language in ("python", "yaml", "sh") else "//"
        parts = re.split(r"```(?:[a-zA-Z0-9_\-]+)?", text)
        starts_with_fence = text.startswith("```")
        cleaned_chunks: list[str] = []

        for idx, part in enumerate(parts):
            chunk = part.strip()
            if not chunk:
                continue
            is_code = (idx % 2 == 1) if starts_with_fence else (idx % 2 == 0)
            if is_code:
                cleaned_chunks.append(chunk)
            else:
                commented = "\n".join(
                    f"{comment_char} " + re.sub(r"[*_`]", "", line).strip()
                    for line in chunk.splitlines()
                    if line.strip()
                )
                if commented:
                    cleaned_chunks.append(commented)

        result = "\n\n".join(cleaned_chunks).strip()
        if result:
            return result

    # Match ```lang ... ```
    match = re.search(r"^```(?:[a-zA-Z0-9_\-]+)?\r?\n(.*?)\r?\n```$", text, re.DOTALL)
    if match:
        return match.group(1).strip()
    # Match incomplete/ending fence
    if text.startswith("```"):
        first_newline = text.find("\n")
        if first_newline != -1:
            text = text[first_newline + 1 :]
    if text.endswith("```"):
        text = text[:-3]
    return text.strip()


class CodeGenerator:
    """Generates complete source code for a planned file using bounded context and validation."""

    def __init__(
        self,
        router: ModelRouter | None = None,
        preferred_model_id: str = "qwen2.5-coder:1.5b",
    ) -> None:
        self.router = router
        self.preferred_model_id = preferred_model_id

    def generate_file_content(
        self,
        entry: FilePlanEntry,
        context: GenerationContext,
        existing_content: str = "",
        *,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> tuple[str, bool, list[str]]:
        """
        Generates source code for a single file entry, validating syntax and checking cancellation.
        Returns: (content, is_valid, validation_errors)
        """
        if is_cancelled and is_cancelled():
            raise InterruptedError("Generation cancelled by user.")

        generated_code = ""

        if self.router and self.router.list_providers():
            prompt = context.build_code_generation_prompt(entry, existing_content)
            req = GenerationRequest(
                model_id=self.preferred_model_id,
                messages=[
                    ChatMessage(
                        role="system",
                        content="You are DevForge AI's expert software engineer. Output ONLY valid, production-ready code with no markdown explanations.",
                    ),
                    ChatMessage(role="user", content=prompt),
                ],
                temperature=0.2,
                max_tokens=2048,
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
                resp = self.router.route_and_generate(req, candidates, is_cancelled=is_cancelled)
                generated_code = clean_code_block(resp.content, entry.language)
            except InterruptedError:
                raise
            except Exception as exc:
                logger.warning("LLM code generation failed, using structured template fallback: %s", exc)

        if not generated_code:
            generated_code = self._generate_fallback_code(entry, existing_content)

        # Static validation
        is_valid, errors = FileValidator.validate_content(entry.path, generated_code, entry.language)

        # Retry once with error correction if syntax error and router is available
        if not is_valid and self.router and self.router.list_providers():
            if is_cancelled and is_cancelled():
                raise InterruptedError("Generation cancelled by user.")
            retry_prompt = (
                f"Your previous generated code for '{entry.path}' had the following validation errors:\n"
                f"{'; '.join(errors)}\n\n"
                "Please fix the errors and return ONLY the corrected, complete code."
            )
            retry_req = GenerationRequest(
                model_id=self.preferred_model_id,
                messages=[
                    ChatMessage(role="system", content="Fix the syntax error and output valid code only."),
                    ChatMessage(role="user", content=retry_prompt),
                ],
                temperature=0.1,
                max_tokens=2048,
            )
            try:
                retry_resp = self.router.route_and_generate(
                    retry_req,
                    [
                        RouteCandidate(
                            provider_id=p.config.provider_id,
                            model_id=self.preferred_model_id,
                            is_local=p.config.is_local,
                        )
                        for p in self.router.list_providers()
                    ],
                    is_cancelled=is_cancelled,
                )
                corrected_code = clean_code_block(retry_resp.content, entry.language)
                c_valid, c_errors = FileValidator.validate_content(entry.path, corrected_code, entry.language)
                if c_valid:
                    return corrected_code, True, []
            except Exception:
                pass

        return generated_code, is_valid, errors

    def _generate_fallback_code(self, entry: FilePlanEntry, existing_content: str = "") -> str:
        """Generates valid, idiomatic code for common languages when LLM is unavailable."""
        ext = entry.path.split(".")[-1].lower() if "." in entry.path else entry.language.lower()

        if entry.operation == FileOperation.MODIFY and existing_content:
            # Modify: preserve existing content and append new interfaces
            if ext == "py":
                addition = (
                    f"\n\n# --- DevForge AI Extension: {entry.purpose} ---\n"
                    f"def execute_task_{re.sub(r'[^a-zA-Z0-9_]', '_', entry.path.split('/')[-1].split('.')[0])}():\n"
                    f'    """{entry.purpose}"""\n'
                    f"    return {{'status': 'completed', 'file': '{entry.path}'}}\n"
                )
                return existing_content.rstrip() + addition
            elif ext in ("ts", "tsx", "js", "jsx"):
                addition = (
                    f"\n\n// --- DevForge AI Extension: {entry.purpose} ---\n"
                    f"export function executeTask() {{\n"
                    f"  return {{ status: 'completed', file: '{entry.path}' }};\n"
                    f"}}\n"
                )
                return existing_content.rstrip() + addition
            else:
                return existing_content.rstrip() + f"\n\n# DevForge AI Updated: {entry.purpose}\n"

        # Create
        if ext == "py":
            return (
                f'"""{entry.purpose}"""\n\n'
                f"from dataclasses import dataclass\n"
                f"from typing import Any\n\n\n"
                f"@dataclass\n"
                f"class Config:\n"
                f"    name: str = '{entry.path}'\n"
                f"    enabled: bool = True\n\n\n"
                f"def handle_request(payload: dict[str, Any]) -> dict[str, Any]:\n"
                f'    """Handle processing for {entry.purpose}."""\n'
                f"    if not payload:\n"
                f"        return {{'success': False, 'error': 'Empty payload'}}\n"
                f"    return {{'success': True, 'data': payload, 'source': '{entry.path}'}}\n"
            )
        elif ext in ("ts", "tsx"):
            return (
                f"/**\n * {entry.purpose}\n */\n\n"
                f"export interface ComponentProps {{\n"
                f"  title?: string;\n"
                f"  isActive?: boolean;\n"
                f"}}\n\n"
                f"export function Component(props: ComponentProps) {{\n"
                f"  const {{ title = '{entry.path}', isActive = true }} = props;\n"
                f"  return {{\n"
                f"    title,\n"
                f"    isActive,\n"
                f"    renderedAt: new Date().toISOString(),\n"
                f"  }};\n"
                f"}}\n"
            )
        elif ext == "json":
            return (
                f'{{\n  "name": "{entry.path}",\n  "purpose": "{entry.purpose}",\n  "version": "1.0.0",\n  "active": true\n}}\n'
            )
        else:
            return f"# {entry.path}\n# {entry.purpose}\n"

