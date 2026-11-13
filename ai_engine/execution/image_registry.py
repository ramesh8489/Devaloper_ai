"""Allowlisted runtime image registry enforcing strictly approved execution images."""

from __future__ import annotations

from ai_engine.execution.contracts import RuntimeSpec
from ai_engine.execution.exceptions import RuntimeImageNotAllowedError

# Strictly allowlisted container runtimes for DevForge AI Phase 5
DEFAULT_RUNTIMES: dict[str, RuntimeSpec] = {
    "python3": RuntimeSpec(
        id="python3",
        display_name="Python 3.13 (Slim)",
        image="python:3.13-slim",
        default_command_prefix=["python", "-u"],
        allowed_extensions=[".py"],
        version_command=["python", "--version"],
        description="Official lightweight Python 3.13 Linux container environment.",
    ),
    "node20": RuntimeSpec(
        id="node20",
        display_name="Node.js 20 (Slim)",
        image="node:20-slim",
        default_command_prefix=["node"],
        allowed_extensions=[".js", ".mjs"],
        version_command=["node", "--version"],
        description="Official lightweight Node.js 20 Linux container environment.",
    ),
    "test_runtime": RuntimeSpec(
        id="test_runtime",
        display_name="Docker Hello-World (Diagnostic)",
        image="hello-world:latest",
        default_command_prefix=[],
        allowed_extensions=[],
        version_command=[],
        description="Minimal diagnostic image for Docker verification.",
    ),
}


class SandboxImageRegistry:
    """Registry managing authorized execution images and rejecting untrusted images."""

    def __init__(self, runtimes: dict[str, RuntimeSpec] | None = None) -> None:
        self._runtimes = runtimes or dict(DEFAULT_RUNTIMES)

    def list_runtimes(self) -> list[RuntimeSpec]:
        """Returns all approved runtimes."""
        return list(self._runtimes.values())

    def get_runtime(self, runtime_id: str) -> RuntimeSpec:
        """Retrieves runtime specification or raises error if unapproved."""
        norm_id = (runtime_id or "").strip().lower()
        # Also allow matching by image name
        for spec in self._runtimes.values():
            if spec.id == norm_id or spec.image.lower() == norm_id:
                return spec

        allowed = [f"{spec.id} ({spec.image})" for spec in self._runtimes.values()]
        raise RuntimeImageNotAllowedError(
            f"Requested runtime '{runtime_id}' is not in the approved image allowlist. Allowed: {', '.join(allowed)}"
        )

    def is_allowed_image(self, image_tag: str) -> bool:
        """Returns True if the exact image tag is in the allowlist."""
        norm = image_tag.strip().lower()
        return any(spec.image.lower() == norm for spec in self._runtimes.values())
