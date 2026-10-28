from django.conf import settings
from django.db import models


class AuditEvent(models.Model):
    """Nhật ký bất biến cho lịch hẹn hoặc phiếu sửa chữa."""

    appointment = models.ForeignKey(
        "appointments.Appointment", on_delete=models.PROTECT,
        null=True, blank=True,
        related_name="audit_events", verbose_name="Lịch hẹn",
    )
    order = models.ForeignKey(
        "workshop.RepairOrder", on_delete=models.PROTECT,
        null=True, blank=True,
        related_name="audit_events", verbose_name="Phiếu sửa chữa",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="audit_events", verbose_name="Người thao tác",
    )
    action = models.CharField("Hành động", max_length=64)
    before_state = models.CharField(
        "Trạng thái trước", max_length=32, default="", blank=True,
    )
    after_state = models.CharField(
        "Trạng thái sau", max_length=32, default="", blank=True,
    )
    details = models.JSONField("Chi tiết", default=dict, blank=True)
    created_at = models.DateTimeField("Thời điểm", auto_now_add=True)

    class Meta:
        db_table = "audit_event"
        indexes = [
            models.Index(
                fields=["order", "created_at"],
                name="ix_audit_order_time",
            ),
            models.Index(
                fields=["appointment", "created_at"],
                name="ix_audit_appt_time",
            ),
        ]
        verbose_name = "Nhật ký"
        verbose_name_plural = "Nhật ký"

    def __str__(self):
        target = f"Appointment #{self.appointment_id}" if self.appointment_id else f"Order #{self.order_id}"
        return f"[{self.action}] {target} by {self.actor}"

    def clean(self):
        from django.core.exceptions import ValidationError
        # XOR: exactly one of appointment/order must be set
        has_appt = self.appointment_id is not None
        has_order = self.order_id is not None
        if has_appt == has_order:
            raise ValidationError(
                "Phải có đúng một trong appointment hoặc order."
            )
