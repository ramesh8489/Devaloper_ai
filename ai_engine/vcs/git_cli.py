"""Safe, injection-free Git CLI execution wrapper."""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
from pathlib import Path
from typing import Sequence

from ai_engine.vcs.exceptions import (
    GitNotInstalledError,
    GitUnsafeCommandError,
    VCSError,
)

logger = logging.getLogger(__name__)

# Disallowed dangerous Git commands and flags that violate security bounds
FORBIDDEN_COMMANDS = frozenset(
    {
        "push",  # Automatic or unreviewed remote push is strictly forbidden
        "filter-branch",
        "update-ref",
        "replace",
    }
)

FORBIDDEN_FLAGS = frozenset(
    {
        "--exec",
        "--upload-pack",
        "--receive-pack",
    }
)


class GitCLI:
    """Safe Git command executor using structured args with shell=False."""

    def __init__(self, executable: str | None = None) -> None:
        self.executable = executable or shutil.which("git")
        if not self.executable:
            raise GitNotInstalledError("Git executable ('git') was not found in system PATH.")

    def run(
        self,
        args: Sequence[str],
        cwd: Path,
        *,
        timeout_seconds: float = 25.0,
        check: bool = True,
        extra_env: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        """
        Executes a Git command with structured arguments.
        Enforces shell=False, argument safety checks, and non-interactive execution.
        """
        if not cwd.exists() or not cwd.is_dir():
            raise VCSError(f"Working directory '{cwd}' does not exist or is not a directory.")

        arg_list = [str(a) for a in args]
        if not arg_list:
            raise GitUnsafeCommandError("Cannot execute empty Git command.")

        cmd = arg_list[0].lower()
        if cmd in FORBIDDEN_COMMANDS:
            raise GitUnsafeCommandError(f"Git command '{cmd}' is forbidden by security policy.")

        # Check for forbidden flags
        for arg in arg_list:
            arg_lower = arg.lower()
            if any(f in arg_lower for f in FORBIDDEN_FLAGS):
                raise GitUnsafeCommandError(f"Git argument '{arg}' contains forbidden flags.")

        # Non-interactive environment to prevent terminal hangs
        env = os.environ.copy()
        env["GIT_TERMINAL_PROMPT"] = "0"
        env["GIT_AUTHOR_NAME"] = env.get("GIT_AUTHOR_NAME", "DevForge AI")
        env["GIT_AUTHOR_EMAIL"] = env.get("GIT_AUTHOR_EMAIL", "agent@devforge.local")
        env["GIT_COMMITTER_NAME"] = env.get("GIT_COMMITTER_NAME", "DevForge AI")
        env["GIT_COMMITTER_EMAIL"] = env.get("GIT_COMMITTER_EMAIL", "agent@devforge.local")
        if extra_env:
            env.update(extra_env)

        full_command = [self.executable] + arg_list
        logger.debug("Executing Git CLI: %s (cwd=%s)", full_command, cwd)

        try:
            result = subprocess.run(
                full_command,
                cwd=str(cwd),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                shell=False,  # Strict invariant: never use shell
                timeout=timeout_seconds,
                check=False,
                encoding="utf-8",
                errors="replace",
                env=env,
            )
        except subprocess.TimeoutExpired as exc:
            raise VCSError(
                f"Git command '{arg_list[0]}' timed out after {timeout_seconds} seconds in '{cwd}'."
            ) from exc
        except FileNotFoundError as exc:
            raise GitNotInstalledError(f"Git binary not found at '{self.executable}'.") from exc
        except Exception as exc:
            raise VCSError(f"Failed to execute Git command '{arg_list[0]}': {exc}") from exc

        if check and result.returncode != 0:
            err_msg = (result.stderr or result.stdout or "").strip()
            raise VCSError(
                f"Git command '{' '.join(arg_list)}' failed with exit code {result.returncode}: {err_msg}"
            )

        return result

