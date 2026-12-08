"""
core/services.py – Dịch vụ tạo và quản lý thông báo trong ứng dụng (Bell Notification)
kết hợp gửi Email tự động cho khách hàng và quản lý.
"""

from django.conf import settings
from django.core.mail import EmailMessage

from accounts.models import User

from .models import Notification


def send_system_email(*, recipient_email, subject, message, attachments=None):
    """
    Gửi email thông báo từ hệ thống GaraManager (hỗ trợ đính kèm file PDF).
    An toàn, không làm gián đoạn giao dịch nếu lỗi SMTP.
    """
    if not recipient_email:
        return False
    try:
        full_subject = f"[GaraManager] {subject}"
        email_body = (
            f"Xin chào,\n\n"
            f"{message}\n\n"
            f"---\n"
            f"Hệ thống Quản lý Dịch vụ & Bảo dưỡng Ô tô GaraManager\n"
            f"Hotline hỗ trợ: 1900 6868"
        )
        email = EmailMessage(
            subject=full_subject,
            body=email_body,
            from_email=getattr(settings, "DEFAULT_FROM_EMAIL", "no-reply@garamanager.vn"),
            to=[recipient_email],
        )
        for attachment in attachments or []:
            if isinstance(attachment, (list, tuple)) and len(attachment) == 3:
                filename, content, mimetype = attachment
                email.attach(filename, content, mimetype)
        email.send(fail_silently=True)
        return True
    except Exception:
        return False


def notify_user(*, recipient, title, message, link, icon="bi-bell-fill", color="primary", send_email=True, attachments=None):
    """Tạo thông báo hình chuông cho một người dùng cụ thể và gửi email kèm theo (có thể đính kèm PDF)."""
    if not recipient or not recipient.is_active:
        return None
    notif = Notification.objects.create(
        recipient=recipient,
        title=title,
        message=message,
        link=link,
        icon=icon,
        color=color,
    )
    if send_email and getattr(recipient, "email", None):
        send_system_email(
            recipient_email=recipient.email,
            subject=title,
            message=message,
            attachments=attachments,
        )
    return notif


def notify_managers(*, title, message, link, icon="bi-bell-fill", color="primary", exclude_user=None, send_email=False):
    """Tạo thông báo cho tất cả Quản lý và Admin đang hoạt động."""
    managers = User.objects.filter(is_active=True).filter(
        role=User.ROLE_MANAGER
    ) | User.objects.filter(is_active=True, is_superuser=True)
    managers = managers.distinct()
    if exclude_user:
        managers = managers.exclude(pk=exclude_user.pk)

    manager_list = list(managers)
    notifications = [
        Notification(
            recipient=mgr,
            title=title,
            message=message,
            link=link,
            icon=icon,
            color=color,
        )
        for mgr in manager_list
    ]
    if notifications:
        Notification.objects.bulk_create(notifications)
    if send_email:
        for mgr in manager_list:
            if getattr(mgr, "email", None):
                send_system_email(
                    recipient_email=mgr.email,
                    subject=title,
                    message=message,
                )
    return notifications
