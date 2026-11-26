"""Playwright-based Browser Automation and Inspection Engine for DevForge AI Phase 7."""

from __future__ import annotations

import base64
import glob
import logging
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from ai_engine.browser.contracts import (
    BrowserActionItem,
    BrowserActionResult,
    BrowserActionType,
    BrowserTaskRequest,
    BrowserTaskResult,
    BrowserTaskStatus,
    ConsoleLogEntry,
    ConsoleLogLevel,
    PageInspectionResult,
    ScreenshotData,
)
from ai_engine.browser.exceptions import (
    BrowserEngineError,
    BrowserLaunchError,
    BrowserTimeoutError,
    ElementNotFoundError,
    InvalidPreviewURLError,
    SessionConcurrencyError,
)
from ai_engine.preview.port_manager import PortManager
from ai_engine.security.ssrf_validator import SSRFValidator, SSRFValidationError

logger = logging.getLogger(__name__)


def find_chromium_executable() -> str | None:
    """Finds installed Chromium executable in standard local ms-playwright directories."""
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    if local_app_data:
        pattern = os.path.join(local_app_data, "ms-playwright", "chromium-*", "chrome-win64", "chrome.exe")
        matches = glob.glob(pattern)
        if matches:
            return matches[0]
        # Also check standard edge or chrome if available
        for fallback in [
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        ]:
            if os.path.exists(fallback):
                return fallback
    return None


class BrowserManager:
    """
    Manages isolated, sequential headless browser sessions using Playwright.
    Enforces the single-session lock to protect hardware constraints (Intel i3 / 8GB RAM).
    """

    _execution_lock = threading.Lock()

    def __init__(self, executable_path: str | None = None) -> None:
        self.executable_path = executable_path or find_chromium_executable()

    def run_browser_task(
        self,
        request: BrowserTaskRequest,
        task_id: str = "task-01",
        output_dir: Path | None = None,
        is_cancelled: Callable[[], bool] | None = None,
    ) -> BrowserTaskResult:
        """
        Executes a bounded browser automation task sequentially under the execution lock.
        Performs navigation, UI actions, screenshot capture, DOM inspection, and console log collection.
        """
        # Validate target URL loopback isolation or SSRF constraints
        if request.target_url:
            try:
                PortManager.validate_preview_url(request.target_url)
            except Exception as exc:
                raise InvalidPreviewURLError(str(exc))

        # Check if remote dedicated browser service is configured
        service_url = os.environ.get("BROWSER_SERVICE_URL", "").rstrip("/")
        if service_url:
            token = os.environ.get("BROWSER_SERVICE_TOKEN") or os.environ.get("EXECUTION_SERVICE_TOKEN") or os.environ.get("DEVFORGE_ENCRYPTION_KEY") or ""
            headers = {"X-DevForge-Execution-Token": token, "Content-Type": "application/json"}
            payload = {
                "request": request.model_dump(),
                "task_id": task_id,
            }
            try:
                import httpx
                resp = httpx.post(
                    f"{service_url}/task",
                    headers=headers,
                    json=payload,
                    timeout=float(request.timeout_seconds + 15),
                )
                if resp.status_code == 200:
                    return BrowserTaskResult(**resp.json())
                elif resp.status_code == 409:
                    raise SessionConcurrencyError(resp.json().get("detail", "Browser session concurrency error"))
                elif resp.status_code == 400:
                    raise InvalidPreviewURLError(resp.json().get("detail", "Invalid preview URL"))
                elif resp.status_code == 504:
                    raise BrowserTimeoutError(resp.json().get("detail", "Browser task timed out"))
                else:
                    raise BrowserEngineError(f"Browser service error (HTTP {resp.status_code}): {resp.text[:200]}")
            except (SessionConcurrencyError, InvalidPreviewURLError, BrowserTimeoutError, BrowserEngineError):
                raise
            except Exception as exc:
                raise BrowserEngineError(f"Failed to communicate with browser service at {service_url}: {exc}")

        # Enforce sequential execution lock
        acquired = self._execution_lock.acquire(timeout=request.timeout_seconds)
        if not acquired:
            raise SessionConcurrencyError(
                "Browser execution lock is currently held by another active session. "
                "DevForge enforces sequential browser execution to respect limited host memory."
            )

        start_time = time.time()
        actions_executed: list[BrowserActionResult] = []
        screenshots: list[ScreenshotData] = []
        console_logs: list[ConsoleLogEntry] = []
        inspection: PageInspectionResult | None = None
        task_status = BrowserTaskStatus.RUNNING
        error_message = ""

        try:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as p:
                launch_kwargs: dict[str, Any] = {
                    "headless": True,
                    "args": [
                        "--disable-gpu",
                        "--disable-dev-shm-usage",
                        "--disable-extensions",
                    ],
                }
                if self.executable_path and os.path.exists(self.executable_path):
                    launch_kwargs["executable_path"] = self.executable_path

                try:
                    browser = p.chromium.launch(**launch_kwargs)
                except Exception as exc:
                    # Retry without executable_path if explicit path failed
                    if "executable_path" in launch_kwargs:
                        launch_kwargs.pop("executable_path")
                        browser = p.chromium.launch(**launch_kwargs)
                    else:
                        raise BrowserLaunchError(f"Failed to launch Playwright Chromium: {exc}")

                try:
                    # PRODUCTION HARDENING: TLS certificate verification strictly preserved by default
                    ignore_https = os.environ.get("DEVFORGE_BROWSER_IGNORE_HTTPS_ERRORS", "False").lower() in ("1", "true")
                    context = browser.new_context(
                        viewport={"width": 1280, "height": 720},
                        ignore_https_errors=ignore_https,
                    )

                    # Extract authorized preview origin/port from target_url for strict route validation
                    authorized_host: str | None = None
                    authorized_port: int | None = None
                    if request.target_url:
                        from urllib.parse import urlparse
                        parsed_target = urlparse(request.target_url)
                        authorized_host = (parsed_target.hostname or "").lower()
                        authorized_port = parsed_target.port

                    # Playwright Route Interception: Enforce deep SSRF, IP range & DNS Rebinding blocking
                    def ssrf_guard_route(route, req_obj):
                        req_url = req_obj.url
                        try:
                            val_res = SSRFValidator.validate_url(
                                req_url,
                                authorized_preview_port=authorized_port,
                                allow_public_web=True,
                            )
                        except Exception as exc:
                            logger.warning("SSRF validation error on '%s': %s", req_url, exc)
                            route.abort("blockedbyclient")
                            return

                        if not val_res.is_allowed:
                            logger.warning("SSRF blocked request to '%s': %s", req_url, val_res.reason)
                            console_logs.append(
                                ConsoleLogEntry(
                                    level=ConsoleLogLevel.ERROR,
                                    text=f"DevForge Security: Prohibited request destination ({val_res.reason})",
                                    location=req_url[:250],
                                    timestamp=datetime.now(timezone.utc).isoformat(),
                                )
                            )
                            route.abort("blockedbyclient")
                            return

                        route.continue_()

                    context.route("**/*", ssrf_guard_route)
                    page = context.new_page()

                    # Redirect auditing: Inspect HTTP 3xx responses for SSRF/rebinding destinations
                    def on_response(resp):
                        if resp.status in (301, 302, 303, 307, 308):
                            loc = resp.headers.get("location")
                            if loc:
                                from urllib.parse import urljoin
                                target = urljoin(resp.url, loc)
                                val = SSRFValidator.validate_url(target, authorized_preview_port=authorized_port, allow_public_web=True)
                                if not val.is_allowed:
                                    logger.warning("SSRF blocked redirect target '%s': %s", target, val.reason)
                                    console_logs.append(
                                        ConsoleLogEntry(
                                            level=ConsoleLogLevel.ERROR,
                                            text=f"DevForge Security: Blocked redirect destination ({val.reason})",
                                            location=target[:250],
                                            timestamp=datetime.now(timezone.utc).isoformat(),
                                        )
                                    )
                    page.on("response", on_response)

                    # 1. Attach Console, PageError, and Network listeners
                    def on_console(msg):
                        text = msg.text
                        msg_type = msg.type.lower()
                        level = ConsoleLogLevel.LOG
                        if msg_type in ("warn", "warning"):
                            level = ConsoleLogLevel.WARNING
                        elif msg_type == "error":
                            level = ConsoleLogLevel.ERROR
                        elif msg_type == "info":
                            level = ConsoleLogLevel.INFO

                        loc = f"{msg.location.get('url', '')}:{msg.location.get('lineNumber', '')}" if msg.location else ""
                        console_logs.append(
                            ConsoleLogEntry(
                                level=level,
                                text=text[:1000],
                                location=loc[:250],
                                timestamp=datetime.now(timezone.utc).isoformat(),
                            )
                        )

                    def on_page_error(exc):
                        console_logs.append(
                            ConsoleLogEntry(
                                level=ConsoleLogLevel.ERROR,
                                text=str(exc)[:1000],
                                location="window.onerror",
                                timestamp=datetime.now(timezone.utc).isoformat(),
                            )
                        )

                    def on_request_failed(req):
                        failure = req.failure
                        console_logs.append(
                            ConsoleLogEntry(
                                level=ConsoleLogLevel.NETWORK_ERROR,
                                text=f"Failed request: {req.method} {req.url} - {failure}",
                                location=req.url[:250],
                                timestamp=datetime.now(timezone.utc).isoformat(),
                            )
                        )

                    page.on("console", on_console)
                    page.on("pageerror", on_page_error)
                    page.on("requestfailed", on_request_failed)

                    # 2. Initial Page Navigation if target_url specified
                    if request.target_url:
                        if is_cancelled and is_cancelled():
                            task_status = BrowserTaskStatus.CANCELLED
                            return self._build_result(task_id, task_status, request.target_url, actions_executed, inspection, screenshots, console_logs, start_time, "Cancelled by user.")

                        t0 = time.time()
                        try:
                            page.goto(request.target_url, timeout=min(20000, request.timeout_seconds * 1000), wait_until="domcontentloaded")
                            actions_executed.append(
                                BrowserActionResult(
                                    action_type=BrowserActionType.NAVIGATE,
                                    selector=request.target_url,
                                    success=True,
                                    duration_ms=int((time.time() - t0) * 1000),
                                )
                            )
                        except Exception as exc:
                            actions_executed.append(
                                BrowserActionResult(
                                    action_type=BrowserActionType.NAVIGATE,
                                    selector=request.target_url,
                                    success=False,
                                    error_message=str(exc),
                                    duration_ms=int((time.time() - t0) * 1000),
                                )
                            )
                            raise BrowserTimeoutError(f"Navigation to '{request.target_url}' failed: {exc}")

                    # 3. Execute Custom Action Vector
                    for item in request.actions:
                        if is_cancelled and is_cancelled():
                            task_status = BrowserTaskStatus.CANCELLED
                            break

                        act_res = self._execute_action(page, item)
                        actions_executed.append(act_res)
                        if not act_res.success:
                            logger.warning("Browser action %s failed: %s", item.action_type, act_res.error_message)

                    # 4. DOM & Page Inspection
                    if request.inspect_dom and not (is_cancelled and is_cancelled()):
                        inspection = self._inspect_page(page, console_logs)

                    # 5. Capture Final / Key Screenshot
                    if request.capture_screenshot and not (is_cancelled and is_cancelled()):
                        shot = self._capture_screenshot(page, task_id, output_dir)
                        if shot:
                            screenshots.append(shot)

                    task_status = BrowserTaskStatus.COMPLETED
                finally:
                    try:
                        context.close()
                        browser.close()
                    except Exception:
                        pass

        except BrowserTimeoutError as exc:
            task_status = BrowserTaskStatus.TIMEOUT
            error_message = str(exc)
        except Exception as exc:
            task_status = BrowserTaskStatus.FAILED
            error_message = str(exc)
            logger.error("Browser task execution failed: %s", exc)
        finally:
            self._execution_lock.release()

        return self._build_result(
            task_id=task_id,
            status=task_status,
            url=request.target_url,
            actions_executed=actions_executed,
            inspection=inspection,
            screenshots=screenshots,
            console_logs=console_logs,
            start_time=start_time,
            error_message=error_message,
        )

    def _execute_action(self, page: Any, item: BrowserActionItem) -> BrowserActionResult:
        """Executes an individual browser action (click, fill, wait, screenshot, etc.)."""
        t0 = time.time()
        try:
            if item.action_type == BrowserActionType.NAVIGATE:
                PortManager.validate_preview_url(item.selector)
                page.goto(item.selector, timeout=item.timeout_ms, wait_until="domcontentloaded")

            elif item.action_type == BrowserActionType.CLICK:
                if not page.is_visible(item.selector, timeout=item.timeout_ms):
                    raise ElementNotFoundError(f"Selector '{item.selector}' is not visible or clickable.")
                page.click(item.selector, timeout=item.timeout_ms)

            elif item.action_type == BrowserActionType.FILL:
                if not page.is_visible(item.selector, timeout=item.timeout_ms):
                    raise ElementNotFoundError(f"Selector '{item.selector}' is not visible for text input.")
                page.fill(item.selector, item.value, timeout=item.timeout_ms)

            elif item.action_type == BrowserActionType.WAIT:
                if item.selector:
                    page.wait_for_selector(item.selector, timeout=item.timeout_ms)
                else:
                    ms = int(item.value) if item.value.isdigit() else 1000
                    page.wait_for_timeout(min(5000, ms))

            elif item.action_type == BrowserActionType.EVALUATE:
                page.evaluate(item.value)

            return BrowserActionResult(
                action_type=item.action_type,
                selector=item.selector,
                value=item.value,
                success=True,
                duration_ms=int((time.time() - t0) * 1000),
            )
        except Exception as exc:
            return BrowserActionResult(
                action_type=item.action_type,
                selector=item.selector,
                value=item.value,
                success=False,
                error_message=str(exc)[:500],
                duration_ms=int((time.time() - t0) * 1000),
            )

    def _inspect_page(self, page: Any, console_logs: list[ConsoleLogEntry]) -> PageInspectionResult:
        """Extracts structural DOM counts and metadata from the active page."""
        try:
            title = page.title() or ""
            url = page.url or ""
            dom_count = page.evaluate("() => document.querySelectorAll('*').length") or 0
            buttons_count = page.evaluate("() => document.querySelectorAll('button, input[type=\"button\"], input[type=\"submit\"]').length") or 0
            inputs_count = page.evaluate("() => document.querySelectorAll('input:not([type=\"hidden\"]), textarea, select').length") or 0
            links_count = page.evaluate("() => document.querySelectorAll('a[href]').length") or 0

            # Collect headings
            headings_raw = page.evaluate(
                "() => Array.from(document.querySelectorAll('h1, h2, h3')).slice(0, 10).map(h => (h.textContent || '').trim()).filter(Boolean)"
            ) or []

            err_count = len([c for c in console_logs if c.level in (ConsoleLogLevel.ERROR, ConsoleLogLevel.NETWORK_ERROR)])

            return PageInspectionResult(
                url=url,
                title=title[:200],
                dom_elements_count=int(dom_count),
                headings=[str(h)[:100] for h in headings_raw],
                buttons_count=int(buttons_count),
                inputs_count=int(inputs_count),
                links_count=int(links_count),
                console_errors_count=err_count,
            )
        except Exception as exc:
            logger.warning("DOM inspection had error: %s", exc)
            return PageInspectionResult(
                url=getattr(page, "url", ""),
                title=getattr(page, "title", lambda: "")(),
                dom_elements_count=0,
                console_errors_count=len([c for c in console_logs if c.level == ConsoleLogLevel.ERROR]),
            )

    def _capture_screenshot(self, page: Any, task_id: str, output_dir: Path | None) -> ScreenshotData | None:
        """Captures page viewport as compressed PNG and base64 string."""
        try:
            png_bytes = page.screenshot(type="png", full_page=False)
            b64_str = base64.b64encode(png_bytes).decode("utf-8")

            file_path = ""
            if output_dir:
                output_dir.mkdir(parents=True, exist_ok=True)
                filename = f"screenshot_{task_id}_{int(time.time())}.png"
                disk_file = output_dir / filename
                disk_file.write_bytes(png_bytes)
                file_path = str(disk_file)

            return ScreenshotData(
                caption=f"Screenshot at {datetime.now(timezone.utc).strftime('%H:%M:%S UTC')}",
                base64_data=b64_str,
                file_path=file_path,
                width=1280,
                height=720,
                created_at=datetime.now(timezone.utc).isoformat(),
            )
        except Exception as exc:
            logger.warning("Failed to capture screenshot: %s", exc)
            return None

    def _build_result(
        self,
        task_id: str,
        status: BrowserTaskStatus,
        url: str,
        actions_executed: list[BrowserActionResult],
        inspection: PageInspectionResult | None,
        screenshots: list[ScreenshotData],
        console_logs: list[ConsoleLogEntry],
        start_time: float,
        error_message: str = "",
    ) -> BrowserTaskResult:
        duration_ms = int((time.time() - start_time) * 1000)
        return BrowserTaskResult(
            task_id=task_id,
            status=status,
            url=url,
            actions_executed=actions_executed,
            inspection=inspection,
            screenshots=screenshots,
            console_logs=console_logs,
            duration_ms=duration_ms,
            error_message=error_message,
        )

