"""Static code and content validation without code execution."""

from __future__ import annotations

import ast
import json
import re


PLACEHOLDER_PATTERNS = [
    re.compile(r"//\s*(?:TODO:?\s*)?(?:implement|placeholder|add code later)", re.IGNORECASE),
    re.compile(r"#\s*(?:TODO:?\s*)?(?:implement|placeholder|your code here)", re.IGNORECASE),
    re.compile(r"^\s*pass\s*#\s*stub", re.MULTILINE | re.IGNORECASE),
    re.compile(r"throw new Error\(['\"]Not implemented['\"]\)", re.IGNORECASE),
]


class FileValidator:
    """Performs safe static validation on generated source code."""

    @classmethod
    def validate_content(cls, path: str, content: str, language: str) -> tuple[bool, list[str]]:
        errors: list[str] = []

        if not content or not content.strip():
            return False, ["Generated file content is completely empty."]

        # Check UTF-8 validity
        try:
            content.encode("utf-8")
        except UnicodeEncodeError as exc:
            errors.append(f"Content contains invalid UTF-8 encoding: {exc}")

        # Check for obvious placeholder implementations
        for pattern in PLACEHOLDER_PATTERNS:
            if pattern.search(content):
                errors.append(f"Content contains forbidden placeholder or stub pattern matching '{pattern.pattern}'.")

        ext = path.split(".")[-1].lower() if "." in path else language.lower()

        # Language-specific static AST / parsing validation
        if ext in ("py", "python"):
            cls._validate_python(content, errors)
        elif ext in ("json",):
            cls._validate_json(content, errors)
        elif ext in ("ts", "tsx", "js", "jsx", "typescript", "javascript"):
            cls._validate_javascript_typescript(content, errors)

        return len(errors) == 0, errors

    @classmethod
    def _validate_python(cls, content: str, errors: list[str]) -> None:
        try:
            ast.parse(content)
        except SyntaxError as exc:
            errors.append(f"Python syntax error at line {exc.lineno}, col {exc.offset}: {exc.msg}")
        except Exception as exc:
            errors.append(f"Failed to parse Python code: {exc}")

    @classmethod
    def _validate_json(cls, content: str, errors: list[str]) -> None:
        try:
            json.loads(content)
        except json.JSONDecodeError as exc:
            errors.append(f"Invalid JSON format at line {exc.lineno}, col {exc.colno}: {exc.msg}")

    @classmethod
    def _validate_javascript_typescript(cls, content: str, errors: list[str]) -> None:
        # Check balanced brackets/braces/parentheses (excluding comments and strings)
        stack: list[tuple[str, int]] = []
        pairs = {")": "(", "}": "{", "]": "["}
        opens = set(pairs.values())
        closes = set(pairs.keys())

        # Simple state scanner ignoring comments and string literals
        in_single_quote = False
        in_double_quote = False
        in_backtick = False
        in_line_comment = False
        in_block_comment = False
        escape = False

        lines = content.splitlines()
        for line_num, line in enumerate(lines, 1):
            in_line_comment = False
            i = 0
            while i < len(line):
                char = line[i]
                next_char = line[i + 1] if i + 1 < len(line) else ""

                if escape:
                    escape = False
                    i += 1
                    continue

                if char == "\\":
                    escape = True
                    i += 1
                    continue

                if in_block_comment:
                    if char == "*" and next_char == "/":
                        in_block_comment = False
                        i += 2
                        continue
                    i += 1
                    continue

                if in_line_comment:
                    i += 1
                    continue

                if in_single_quote:
                    if char == "'":
                        in_single_quote = False
                    i += 1
                    continue

                if in_double_quote:
                    if char == '"':
                        in_double_quote = False
                    i += 1
                    continue

                if in_backtick:
                    if char == "`":
                        in_backtick = False
                    i += 1
                    continue

                # Check comment starts
                if char == "/" and next_char == "/":
                    in_line_comment = True
                    i += 2
                    continue
                if char == "/" and next_char == "*":
                    in_block_comment = True
                    i += 2
                    continue

                # Check string literal starts
                if char == "'":
                    in_single_quote = True
                    i += 1
                    continue
                if char == '"':
                    in_double_quote = True
                    i += 1
                    continue
                if char == "`":
                    in_backtick = True
                    i += 1
                    continue

                # Check delimiters
                if char in opens:
                    stack.append((char, line_num))
                elif char in closes:
                    expected = pairs[char]
                    if not stack or stack[-1][0] != expected:
                        errors.append(f"Mismatched delimiter '{char}' at line {line_num}.")
                        return
                    stack.pop()

                i += 1

        if stack:
            unmatched, line_num = stack[-1]
            errors.append(f"Unclosed delimiter '{unmatched}' opened at line {line_num}.")

