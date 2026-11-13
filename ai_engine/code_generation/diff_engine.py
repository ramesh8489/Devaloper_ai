"""Unified diff calculation and line change analysis."""

from __future__ import annotations

import difflib

from ai_engine.code_generation.contracts import DiffResult, FileOperation
from ai_engine.code_generation.workspace_manager import compute_sha256


class DiffEngine:
    """Calculates unified diffs and addition/deletion statistics between file versions."""

    @classmethod
    def generate_diff(
        cls,
        path: str,
        operation: FileOperation,
        original_content: str,
        generated_content: str,
    ) -> DiffResult:
        orig_lines = original_content.splitlines(keepends=True)
        gen_lines = generated_content.splitlines(keepends=True)

        from_file = f"a/{path}" if operation == FileOperation.MODIFY else "/dev/null"
        to_file = f"b/{path}"

        diff = list(
            difflib.unified_diff(
                orig_lines,
                gen_lines,
                fromfile=from_file,
                tofile=to_file,
                lineterm="",
            )
        )

        unified_diff_str = "\n".join(diff)

        added = 0
        removed = 0
        for line in diff:
            if line.startswith("+") and not line.startswith("+++"):
                added += 1
            elif line.startswith("-") and not line.startswith("---"):
                removed += 1

        orig_hash = compute_sha256(original_content) if original_content else ""
        gen_hash = compute_sha256(generated_content) if generated_content else ""

        return DiffResult(
            path=path,
            operation=operation,
            unified_diff=unified_diff_str,
            added_lines_count=added,
            removed_lines_count=removed,
            original_hash=orig_hash,
            generated_hash=gen_hash,
        )

