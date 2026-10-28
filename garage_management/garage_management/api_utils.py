"""
API utilities – BusinessError, envelope, adapter HTML/JSON.
"""

import json

from django.http import JsonResponse


class BusinessError(Exception):
    """Lỗi nghiệp vụ với mã và thông báo rõ ràng."""

    def __init__(self, message, code="BUSINESS_ERROR", status=400, details=None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status = status
        self.details = details or {}


def error_response(error: BusinessError):
    """Trả về JSON error response từ BusinessError."""
    return JsonResponse(
        {
            "error": {
                "code": error.code,
                "message": error.message,
                "details": error.details,
            }
        },
        status=error.status,
    )


def success_response(data=None, status=200):
    """Trả về JSON success response."""
    body = {"success": True}
    if data is not None:
        body["data"] = data
    return JsonResponse(body, status=status)


def is_json_request(request):
    """Check if request expects JSON response."""
    accept = request.META.get("HTTP_ACCEPT", "")
    content_type = request.content_type or ""
    return (
        "application/json" in accept
        or "application/json" in content_type
        or request.headers.get("X-Requested-With") == "XMLHttpRequest"
    )


def parse_json_body(request):
    """Parse JSON body from request."""
    try:
        return json.loads(request.body)
    except (json.JSONDecodeError, ValueError):
        raise BusinessError("Dữ liệu JSON không hợp lệ.", code="INVALID_JSON")
