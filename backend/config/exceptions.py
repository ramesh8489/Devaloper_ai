"""Safe DRF exception handling that prevents leaking internal tracebacks or secrets."""

import logging

from django.core.exceptions import PermissionDenied, ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework import status
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger("devforge.api")


def custom_exception_handler(exc, context):
    if isinstance(exc, DjangoValidationError):
        exc = ValidationError(exc.message_dict if hasattr(exc, "message_dict") else exc.messages)

    response = exception_handler(exc, context)
    if response is not None:
        code = getattr(exc, "default_code", "api_error")
        if isinstance(exc, APIException):
            message = "Request validation failed." if response.status_code == 400 else str(exc.detail)
        elif isinstance(exc, Http404):
            code = "not_found"
            message = "Requested resource was not found."
        elif isinstance(exc, PermissionDenied):
            code = "permission_denied"
            message = "You do not have permission to perform this action."
        else:
            message = "Request failed."

        return Response(
            {
                "success": False,
                "error": {
                    "code": code,
                    "message": message,
                    "details": response.data,
                },
            },
            status=response.status_code,
        )

    logger.exception("Unhandled server exception in %s", context.get("view"))
    return Response(
        {
            "success": False,
            "error": {
                "code": "internal_server_error",
                "message": "An unexpected internal error occurred.",
            },
        },
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )

