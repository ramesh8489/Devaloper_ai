"""Standardized API response envelope helpers."""

from rest_framework import status
from rest_framework.response import Response


def api_success(data=None, *, message: str = "ok", status_code: int = status.HTTP_200_OK) -> Response:
    return Response(
        {
            "success": True,
            "message": message,
            "data": data,
        },
        status=status_code,
    )


def api_error(
    *,
    code: str,
    message: str,
    details=None,
    status_code: int = status.HTTP_400_BAD_REQUEST,
) -> Response:
    payload = {
        "success": False,
        "error": {
            "code": code,
            "message": message,
        },
    }
    if details is not None:
        payload["error"]["details"] = details
    return Response(payload, status=status_code)

