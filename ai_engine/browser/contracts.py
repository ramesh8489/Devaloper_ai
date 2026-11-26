"""Pydantic contracts for Phase 7 Browser Automation and Inspection."""

from __future__ import annotations

from enum import Enum
from typing import Any
from pydantic import BaseModel, Field


class BrowserActionType(str, Enum):
    NAVIGATE = "navigate"
    CLICK = "click"
    FILL = "fill"
    SCREENSHOT = "screenshot"
    INSPECT = "inspect"
    WAIT = "wait"
    EVALUATE = "evaluate"


class BrowserTaskType(str, Enum):
    NAVIGATE_PAGE = "navigate_page"
    INSPECT_PAGE = "inspect_page"
    INTERACTION_FLOW = "interaction_flow"
    CAPTURE_SCREENSHOT = "capture_screenshot"
    FULL_UI_TEST = "full_ui_test"


class BrowserTaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMEOUT = "timeout"


class BrowserSessionStatus(str, Enum):
    OPEN = "open"
    ACTIVE = "active"
    CLOSED = "closed"
    TIMED_OUT = "timed_out"
    ERROR = "error"


class PreviewSessionStatus(str, Enum):
    STARTING = "starting"
    RUNNING = "running"
    STOPPED = "stopped"
    FAILED = "failed"
    TIMEOUT = "timeout"


class ConsoleLogLevel(str, Enum):
    LOG = "log"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    NETWORK_ERROR = "network_error"


class BrowserActionItem(BaseModel):
    action_type: BrowserActionType
    selector: str = ""
    value: str = ""
    timeout_ms: int = Field(default=10000, ge=500, le=30000)


class BrowserActionResult(BaseModel):
    action_type: BrowserActionType
    selector: str = ""
    value: str = ""
    success: bool
    error_message: str = ""
    duration_ms: int = 0


class ConsoleLogEntry(BaseModel):
    level: ConsoleLogLevel
    text: str = ""
    location: str = ""
    timestamp: str = ""

    def __init__(self, **data):
        if "message" in data and "text" not in data:
            data["text"] = data.pop("message")
        if "source" in data and "location" not in data:
            data["location"] = data.pop("source")
        super().__init__(**data)

    @property
    def message(self) -> str:
        return self.text


class ScreenshotData(BaseModel):
    caption: str = ""
    base64_data: str = ""
    file_path: str = ""
    width: int = 1280
    height: int = 720
    created_at: str = ""

    def __init__(self, **data):
        if "image_base64" in data and "base64_data" not in data:
            data["base64_data"] = data.pop("image_base64")
        super().__init__(**data)

    @property
    def image_base64(self) -> str:
        return self.base64_data


class PageInspectionResult(BaseModel):
    url: str
    title: str = ""
    dom_elements_count: int = 0
    headings: list[str] = Field(default_factory=list)
    buttons_count: int = 0
    inputs_count: int = 0
    links_count: int = 0
    console_errors_count: int = 0


class BrowserTaskRequest(BaseModel):
    task_type: BrowserTaskType = BrowserTaskType.FULL_UI_TEST
    target_url: str = ""
    actions: list[BrowserActionItem] = Field(default_factory=list)
    capture_screenshot: bool = True
    inspect_dom: bool = True
    timeout_seconds: int = Field(default=30, ge=5, le=120)


class BrowserTaskResult(BaseModel):
    task_id: str
    status: BrowserTaskStatus
    url: str = ""
    actions_executed: list[BrowserActionResult] = Field(default_factory=list)
    inspection: PageInspectionResult | None = None
    screenshots: list[ScreenshotData] = Field(default_factory=list)
    console_logs: list[ConsoleLogEntry] = Field(default_factory=list)
    duration_ms: int = 0
    error_message: str = ""

    @property
    def success(self) -> bool:
        return self.status == BrowserTaskStatus.COMPLETED

    @property
    def page_title(self) -> str:
        return self.inspection.title if self.inspection else ""

    @property
    def dom_elements_count(self) -> int:
        return self.inspection.dom_elements_count if self.inspection else 0

    @property
    def actions(self) -> list[BrowserActionResult]:
        return self.actions_executed
