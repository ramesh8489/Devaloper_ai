"""Structured JSON log formatter for DevForge AI production observability."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any


class StructuredLogFormatter(logging.Formatter):
    """
    Formats log records as single-line JSON objects containing
    timestamp, severity, logger name, request ID, user ID, and message.
    """

    def format(self, record: logging.LogRecord) -> str:
        log_entry: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        # Request ID correlation
        request_id = getattr(record, "request_id", None)
        if request_id:
            log_entry["request_id"] = str(request_id)

        # User identification if present on record
        user_id = getattr(record, "user_id", None)
        if user_id:
            log_entry["user_id"] = str(user_id)

        # Exception information if logged
        if record.exc_info:
            log_entry["exception"] = self.formatException(record.exc_info)

        # Extra attributes if provided
        extra = getattr(record, "extra", None)
        if isinstance(extra, dict):
            # Sanitize sensitive keys
            clean_extra = {}
            for k, v in extra.items():
                if any(s in str(k).lower() for s in ("password", "secret", "token", "key", "auth")):
                    clean_extra[k] = "[REDACTED]"
                else:
                    clean_extra[k] = v
            log_entry["extra"] = clean_extra

        return json.dumps(log_entry, default=str)
