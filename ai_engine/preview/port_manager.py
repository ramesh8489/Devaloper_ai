"""Secure loopback port allocator and validator for DevForge AI Phase 7."""

from __future__ import annotations

import logging
import socket
import threading
from typing import Set

from ai_engine.browser.exceptions import PortAllocationError

logger = logging.getLogger(__name__)

SAFE_PORT_RANGE_START = 41000
SAFE_PORT_RANGE_END = 48999
LOOPBACK_HOST = "127.0.0.1"


class PortManager:
    """Manages thread-safe allocation, tracking, and validation of localhost preview ports."""

    _allocated_ports: Set[int] = set()
    _lock = threading.Lock()

    @classmethod
    def is_port_available(cls, port: int, host: str = LOOPBACK_HOST) -> bool:
        """Checks if a TCP port on host is currently unallocated and free to bind."""
        with cls._lock:
            if port in cls._allocated_ports:
                return False

        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(0.5)
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                s.bind((host, port))
                return True
        except OSError:
            return False

    @classmethod
    def allocate_port(cls, preferred_port: int | None = None) -> int:
        """
        Allocates an available loopback TCP port in the safe range.
        If preferred_port is specified, verifies and returns it; otherwise scans for next free port.
        """
        with cls._lock:
            if preferred_port is not None:
                cls.validate_port(preferred_port)
                if preferred_port in cls._allocated_ports:
                    raise PortAllocationError(f"Port {preferred_port} is already allocated to another session.")
                # Verify port is bindable
                try:
                    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                        s.settimeout(0.5)
                        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                        s.bind((LOOPBACK_HOST, preferred_port))
                except OSError as exc:
                    raise PortAllocationError(f"Preferred port {preferred_port} is unavailable on host: {exc}")

                cls._allocated_ports.add(preferred_port)
                logger.info("Allocated preferred loopback port: %d", preferred_port)
                return preferred_port

            # Scan safe port range
            for candidate in range(SAFE_PORT_RANGE_START, SAFE_PORT_RANGE_END):
                if candidate in cls._allocated_ports:
                    continue
                try:
                    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                        s.settimeout(0.2)
                        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                        s.bind((LOOPBACK_HOST, candidate))
                    cls._allocated_ports.add(candidate)
                    logger.info("Allocated loopback port: %d", candidate)
                    return candidate
                except OSError:
                    continue

        raise PortAllocationError(
            f"No available TCP ports in safe preview range {SAFE_PORT_RANGE_START}-{SAFE_PORT_RANGE_END}."
        )

    @classmethod
    def release_port(cls, port: int) -> None:
        """Releases a previously allocated port."""
        with cls._lock:
            cls._allocated_ports.discard(port)
            logger.info("Released loopback port: %d", port)

    @classmethod
    def validate_port(cls, port: int) -> None:
        """Ensures port is within safe, non-privileged port range (1024 - 65535)."""
        if not isinstance(port, int) or port < 1024 or port > 65535:
            raise PortAllocationError(f"Invalid port {port}. Must be an integer between 1024 and 65535.")

    @classmethod
    def validate_preview_url(cls, url: str) -> None:
        """
        Validates that a preview URL is strictly bound to localhost / 127.0.0.1
        on an allowed non-privileged port. Prevents SSRF and unauthorized network egress.
        """
        if not url:
            raise PortAllocationError("Preview URL cannot be empty.")
        
        from urllib.parse import urlparse
        from ai_engine.security.ssrf_validator import SSRFValidator

        url_clean = url.strip()
        try:
            parsed = urlparse(url_clean)
        except Exception as exc:
            raise PortAllocationError(f"Invalid preview URL format: {exc}")

        scheme = (parsed.scheme or "").lower()
        if scheme not in ("http", "https"):
            raise PortAllocationError(f"Insecure scheme '{scheme}'. Only http and https preview URLs are permitted.")

        hostname = (parsed.hostname or "").lower()
        port = parsed.port
        if port is None:
            raise PortAllocationError(f"Insecure preview URL '{url}'. Explicit preview port is required.")

        cls.validate_port(port)

        # Deep validation via SSRFValidator ensuring destination resolves strictly to loopback on designated port
        val_res = SSRFValidator.validate_url(url_clean, authorized_preview_port=port, allow_public_web=False)
        if not val_res.is_allowed:
            raise PortAllocationError(
                f"Insecure preview URL '{url}'. DevForge strictly isolates previews to local loopback (127.0.0.1): {val_res.reason}"
            )


def validate_preview_url(url: str) -> None:
    PortManager.validate_preview_url(url)


_default_port_manager: PortManager | None = None


def get_port_manager() -> PortManager:
    global _default_port_manager
    if _default_port_manager is None:
        _default_port_manager = PortManager()
    return _default_port_manager
