"""Audit logging service with automatic credential redaction."""

from __future__ import annotations

from typing import Any

from apps.audit.models import AuditLog

SENSITIVE_KEYS = frozenset(
    {"password", "api_key", "secret", "token", "refresh", "access", "encrypted_api_key", "authorization"}
)


def _sanitize_details(data: Any) -> Any:
    if isinstance(data, dict):
        cleaned = {}
        for k, v in data.items():
            if str(k).lower() in SENSITIVE_KEYS:
                cleaned[k] = "[REDACTED]"
            else:
                cleaned[k] = _sanitize_details(v)
        return cleaned
    if isinstance(data, list):
        return [_sanitize_details(item) for item in data]
    return data


def _extract_ip(request) -> str | None:
    if request is None:
        return None
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def log_audit_event(
    *,
    action: str,
    resource_type: str,
    resource_id: str = "",
    actor=None,
    status: str = "success",
    request=None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    user_agent = ""
    if request is not None:
        user_agent = (request.META.get("HTTP_USER_AGENT") or "")[:255]
        if actor is None and getattr(request, "user", None) and request.user.is_authenticated:
            actor = request.user

    return AuditLog.objects.create(
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id),
        status=status,
        ip_address=_extract_ip(request),
        user_agent=user_agent,
        details=_sanitize_details(details or {}),
    )

