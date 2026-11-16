"""
core/services.py – Dịch vụ tạo và quản lý thông báo trong ứng dụng.
"""

from accounts.models import User

from .models import Notification


def notify_user(*, recipient, title, message, link, icon="bi-bell-fill", color="primary"):
    """Tạo thông báo cho một người dùng cụ thể."""
    if not recipient or not recipient.is_active:
        return None
    return Notification.objects.create(
        recipient=recipient,
        title=title,
        message=message,
        link=link,
        icon=icon,
        color=color,
    )


def notify_managers(*, title, message, link, icon="bi-bell-fill", color="primary", exclude_user=None):
    """Tạo thông báo cho tất cả Quản lý và Admin đang hoạt động."""
    managers = User.objects.filter(is_active=True).filter(
        role=User.ROLE_MANAGER
    ) | User.objects.filter(is_active=True, is_superuser=True)
    managers = managers.distinct()
    if exclude_user:
        managers = managers.exclude(pk=exclude_user.pk)

    notifications = [
        Notification(
            recipient=mgr,
            title=title,
            message=message,
            link=link,
            icon=icon,
            color=color,
        )
        for mgr in managers
    ]
    if notifications:
        Notification.objects.bulk_create(notifications)
    return notifications

