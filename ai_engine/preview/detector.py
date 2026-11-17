"""Application launch detector determining entry commands, runtimes, and ports for preview."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path

from ai_engine.code_generation.workspace_manager import WorkspaceManager

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AppLaunchSpec:
    runtime: str
    entry_command: list[str]
    container_port: int
    description: str


class AppDetector:
    """Detects application runtime, default entry command, and container port without guessing."""

    @classmethod
    def detect_launch_spec(
        cls,
        workspace: WorkspaceManager,
        custom_entry_file: str = "",
        custom_command: list[str] | None = None,
        custom_container_port: int | None = None,
    ) -> AppLaunchSpec:
        """
        Determines the safe execution spec for launching a project preview inside Docker.
        """
        # If user explicitly provided custom command
        if custom_command:
            port = custom_container_port or 8000
            return AppLaunchSpec(
                runtime="python3",
                entry_command=custom_command,
                container_port=port,
                description="Custom user command",
            )

        # 1. Custom entry file specified
        if custom_entry_file and workspace.file_exists(custom_entry_file):
            ext = Path(custom_entry_file).suffix.lower()
            if ext == ".py":
                return AppLaunchSpec(
                    runtime="python3",
                    entry_command=["python", "-u", custom_entry_file],
                    container_port=custom_container_port or 8000,
                    description=f"Python entry script '{custom_entry_file}'",
                )
            elif ext in (".js", ".mjs"):
                return AppLaunchSpec(
                    runtime="node20",
                    entry_command=["node", custom_entry_file],
                    container_port=custom_container_port or 3000,
                    description=f"Node.js entry script '{custom_entry_file}'",
                )
            elif ext in (".html", ".htm"):
                port = custom_container_port or 8000
                return AppLaunchSpec(
                    runtime="python3",
                    entry_command=["python", "-m", "http.server", str(port)],
                    container_port=port,
                    description="Static HTML directory preview",
                )

        # 2. Check for Node.js package.json
        if workspace.file_exists("package.json"):
            try:
                pkg_data = json.loads(workspace.read_file("package.json"))
                scripts = pkg_data.get("scripts", {})
                if "start" in scripts:
                    return AppLaunchSpec(
                        runtime="node20",
                        entry_command=["npm", "start"],
                        container_port=custom_container_port or 3000,
                        description="Node.js npm start script",
                    )
                if "dev" in scripts:
                    return AppLaunchSpec(
                        runtime="node20",
                        entry_command=["npm", "run", "dev"],
                        container_port=custom_container_port or 5173,
                        description="Node.js npm run dev script",
                    )
            except Exception:
                pass

            if workspace.file_exists("server.js"):
                return AppLaunchSpec(
                    runtime="node20",
                    entry_command=["node", "server.js"],
                    container_port=custom_container_port or 3000,
                    description="Node.js server.js entry",
                )

        # 3. Check for Python Web Applications
        for py_candidate in ("app.py", "main.py", "server.py", "wsgi.py", "manage.py"):
            if workspace.file_exists(py_candidate):
                content = ""
                try:
                    content = workspace.read_file(py_candidate)
                except Exception:
                    pass

                port = custom_container_port or 8000
                if "Flask(" in content:
                    port = custom_container_port or 5000
                elif "FastAPI(" in content or "uvicorn" in content:
                    port = custom_container_port or 8000

                return AppLaunchSpec(
                    runtime="python3",
                    entry_command=["python", "-u", py_candidate],
                    container_port=port,
                    description=f"Python web app '{py_candidate}'",
                )

        # 4. Check for Static HTML sites
        if workspace.file_exists("index.html") or workspace.file_exists("public/index.html"):
            port = custom_container_port or 8000
            return AppLaunchSpec(
                runtime="python3",
                entry_command=["python", "-m", "http.server", str(port)],
                container_port=port,
                description="Static HTML web preview",
            )

        # 5. Default fallback: Lightweight HTTP file server
        fallback_port = custom_container_port or 8000
        return AppLaunchSpec(
            runtime="python3",
            entry_command=["python", "-m", "http.server", str(fallback_port)],
            container_port=fallback_port,
            description="Default directory web preview server",
        )

