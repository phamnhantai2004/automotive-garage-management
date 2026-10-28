"""
accounts/middleware.py – Buộc đổi mật khẩu trước khi dùng nghiệp vụ.
"""

from django.shortcuts import redirect
from django.urls import reverse


class ForcePasswordChangeMiddleware:
    """
    Nếu user.must_change_password=True, chuyển hướng về trang đổi mật khẩu
    trước khi cho phép truy cập bất kỳ URL nào (trừ một số URL an toàn).
    """

    EXEMPT_URLS = [
        "/accounts/change-password/",
        "/accounts/logout/",
        "/static/",
        "/admin/",
    ]

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated and getattr(request.user, "must_change_password", False):
            current_path = request.path
            # Cho phép truy cập các URL được phép
            if not any(current_path.startswith(url) for url in self.EXEMPT_URLS):
                return redirect(
                    reverse("accounts:change_password") + "?next=" + current_path
                )
        return self.get_response(request)
