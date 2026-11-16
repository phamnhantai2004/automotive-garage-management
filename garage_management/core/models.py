"""
core/models.py – Hệ thống thông báo (Notification) cho người dùng.
"""

from django.conf import settings
from django.db import models


class Notification(models.Model):
    """Thông báo trong ứng dụng, nhấn vào để đi đến mục nghiệp vụ tương ứng."""

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
        verbose_name="Người nhận",
    )
    title = models.CharField("Tiêu đề", max_length=150)
    message = models.CharField("Nội dung", max_length=300)
    link = models.CharField("Đường dẫn đích", max_length=255)
    icon = models.CharField("Biểu tượng Bootstrap", max_length=50, default="bi-bell-fill")
    color = models.CharField("Màu sắc", max_length=30, default="primary")
    is_read = models.BooleanField("Đã đọc", default=False)
    created_at = models.DateTimeField("Thời gian tạo", auto_now_add=True)

    class Meta:
        db_table = "notification"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(
                fields=["recipient", "is_read", "-created_at"],
                name="ix_notif_recipient_read",
            ),
        ]
        verbose_name = "Thông báo"
        verbose_name_plural = "Thông báo"

    def __str__(self):
        return f"[{self.recipient.email}] {self.title}"

