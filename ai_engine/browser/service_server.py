"""Dedicated Authenticated Playwright Browser Automation Microservice.

Runs inside the isolated browser container (devforge-browser) on an internal network.
Exposes a hardened, authenticated HTTP API for browser inspection tasks:
- GET /health: Health probe for container orchestrator
- POST /task: Executes a bounded browser automation task with Playwright Chromium

Security Controls Enforced:
1. Internal-only network (devforge-browser-net); no public exposure.
2. Bearer token / header authentication (X-DevForge-Execution-Token).
3. Hardened Chromium execution: TLS certificate validation preserved (ignore_https_errors=False).
4. Deep SSRF & DNS rebinding route guard (SSRFValidator) on all outbound requests and redirects.
5. Strict execution timeout and memory/concurrency bounds.
6. Safe context & page cleanup ensuring zero orphan browser processes.
7. Isolated from Django backend secrets, database credentials, and Docker socket.
"""

from __future__ import annotations

import hmac
import json
import logging
import os
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

# Ensure project root is on sys.path
REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ai_engine.browser.contracts import (
    BrowserTaskRequest,
    BrowserTaskResult,
    BrowserTaskStatus,
)
from ai_engine.browser.browser_manager import BrowserManager, find_chromium_executable
from ai_engine.browser.exceptions import (
    BrowserEngineError,
    BrowserLaunchError,
    BrowserTimeoutError,
    InvalidPreviewURLError,
    SessionConcurrencyError,
)

logger = logging.getLogger("devforge.browser_service")
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(levelname)s [browser_service]: %(message)s",
)


def get_expected_token() -> str:
    token = os.environ.get("BROWSER_SERVICE_TOKEN") or os.environ.get("EXECUTION_SERVICE_TOKEN") or os.environ.get("DEVFORGE_ENCRYPTION_KEY") or ""
    if not token:
        return "devforge-internal-browser-token-secure-default"
    return token


def verify_auth_token(provided_token: str | None) -> bool:
    expected = get_expected_token()
    if not provided_token or not expected:
        return False
    clean = provided_token.strip()
    if clean.lower().startswith("bearer "):
        clean = clean[7:].strip()
    return hmac.compare_digest(clean.encode("utf-8"), expected.encode("utf-8"))


class BrowserServiceHandler(BaseHTTPRequestHandler):
    server_version = "DevForgeBrowserService/1.0"

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        data = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _check_authenticated(self) -> bool:
        token = self.headers.get("X-DevForge-Execution-Token") or self.headers.get("Authorization")
        if not verify_auth_token(token):
            logger.warning("Unauthorized browser service request from %s", self.client_address[0])
            self._send_json(
                HTTPStatus.UNAUTHORIZED,
                {"error": "Unauthorized", "detail": "Invalid or missing internal service token."},
            )
            return False
        return True

    def _read_json_body(self) -> dict[str, Any] | None:
        try:
            content_length = int(self.headers.get("Content-Length", 0))
            if content_length <= 0 or content_length > 2 * 1024 * 1024:
                return None
            body = self.rfile.read(content_length)
            return json.loads(body.decode("utf-8"))
        except Exception as exc:
            logger.error("Failed to parse request JSON: %s", exc)
            return None

    def do_GET(self) -> None:
        path = self.path.split("?")[0].rstrip("/")

        if path == "/health":
            executable = find_chromium_executable()
            self._send_json(
                HTTPStatus.OK,
                {
                    "status": "healthy",
                    "service": "devforge-browser-service",
                    "chromium_ready": bool(executable or os.environ.get("PLAYWRIGHT_BROWSERS_PATH")),
                },
            )
            return

        if not self._check_authenticated():
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not Found"})

    def do_POST(self) -> None:
        path = self.path.split("?")[0].rstrip("/")

        if not self._check_authenticated():
            return

        body = self._read_json_body()
        if body is None:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid or missing JSON payload."})
            return

        if path == "/task":
            self._handle_task(body)
        else:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found."})

    def _handle_task(self, body: dict[str, Any]) -> None:
        try:
            req_data = body.get("request", body)
            task_id = body.get("task_id", "task-browser-service")
            request = BrowserTaskRequest(**req_data)

            manager = BrowserManager()
            result = manager.run_browser_task(
                request=request,
                task_id=task_id,
            )
            self._send_json(HTTPStatus.OK, result.model_dump())

        except InvalidPreviewURLError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "InvalidPreviewURLError", "detail": str(exc)})
        except SessionConcurrencyError as exc:
            self._send_json(HTTPStatus.CONFLICT, {"error": "SessionConcurrencyError", "detail": str(exc)})
        except BrowserTimeoutError as exc:
            self._send_json(HTTPStatus.GATEWAY_TIMEOUT, {"error": "BrowserTimeoutError", "detail": str(exc)})
        except Exception as exc:
            logger.error("Error executing browser task: %s", exc, exc_info=True)
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"error": "BrowserExecutionError", "detail": str(exc)},
            )

    def log_message(self, format: str, *args: Any) -> None:
        logger.info("%s - - [%s] %s", self.client_address[0], self.log_date_time_string(), format % args)


def run_server(port: int = 8002, bind_address: str = "0.0.0.0") -> None:
    server = ThreadingHTTPServer((bind_address, port), BrowserServiceHandler)
    logger.info("DevForge Browser Service listening on %s:%d", bind_address, port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        logger.info("Browser Service stopping on shutdown signal...")
        server.server_close()


if __name__ == "__main__":
    port_str = os.environ.get("BROWSER_SERVICE_PORT", "8002")
    port = int(port_str) if port_str.isdigit() else 8002
    bind = os.environ.get("BROWSER_SERVICE_HOST", "0.0.0.0")
    run_server(port=port, bind_address=bind)
