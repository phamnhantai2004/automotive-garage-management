from django.conf import settings
from django.db import models

from customers.models import Vehicle


class AppointmentSlot(models.Model):
    """Khung tiếp nhận và năng lực của gara."""

    start_at = models.DateTimeField("Bắt đầu", unique=True)
    end_at = models.DateTimeField("Kết thúc")
    capacity = models.PositiveIntegerField("Sức chứa", default=2)
    is_open = models.BooleanField("Đang mở", default=True)

    class Meta:
        db_table = "appointment_slot"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(capacity__gt=0),
                name="ck_slot_capacity_positive",
            ),
        ]
        ordering = ["start_at"]
        verbose_name = "Khung tiếp nhận"
        verbose_name_plural = "Khung tiếp nhận"

    def __str__(self):
        return f"Slot {self.start_at:%d/%m/%Y %H:%M} - {self.end_at:%H:%M} (cap={self.capacity})"

    def occupancy(self):
        """Count CONFIRMED + RECEIVED appointments in this slot."""
        return self.appointments.filter(
            status__in=[
                Appointment.STATUS_CONFIRMED,
                Appointment.STATUS_RECEIVED,
            ]
        ).count()

    @property
    def remaining_capacity(self):
        """Số chỗ còn trống trong khung giờ."""
        rem = self.capacity - self.occupancy()
        return rem if rem > 0 else 0

    @property
    def is_full(self):
        """True nếu khung giờ đã đủ chỗ."""
        return self.remaining_capacity <= 0

    def has_capacity(self):
        return self.occupancy() < self.capacity


class Appointment(models.Model):
    """Yêu cầu lịch hẹn trước khi tiếp nhận xe."""

    STATUS_PENDING = "PENDING"
    STATUS_CONFIRMED = "CONFIRMED"
    STATUS_RECEIVED = "RECEIVED"
    STATUS_CANCELLED = "CANCELLED"
    STATUS_NO_SHOW = "NO_SHOW"
    STATUS_CHOICES = [
        (STATUS_PENDING, "Chờ xác nhận"),
        (STATUS_CONFIRMED, "Đã xác nhận"),
        (STATUS_RECEIVED, "Đã tiếp nhận"),
        (STATUS_CANCELLED, "Đã hủy"),
        (STATUS_NO_SHOW, "Không đến"),
    ]

    vehicle = models.ForeignKey(
        Vehicle,
        on_delete=models.PROTECT,
        related_name="appointments",
        verbose_name="Xe",
    )
    slot = models.ForeignKey(
        AppointmentSlot,
        on_delete=models.PROTECT,
        related_name="appointments",
        verbose_name="Khung tiếp nhận",
    )
    need = models.TextField("Nhu cầu")
    status = models.CharField(
        "Trạng thái",
        max_length=32,
        choices=STATUS_CHOICES,
        default=STATUS_PENDING,
    )
    cancel_reason = models.TextField("Lý do hủy", default="", blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_appointments",
        verbose_name="Người tạo",
    )
    created_at = models.DateTimeField("Ngày tạo", auto_now_add=True)
    updated_at = models.DateTimeField("Cập nhật", auto_now=True)

    class Meta:
        db_table = "appointment"
        indexes = [
            models.Index(
                fields=["vehicle", "slot", "status"],
                name="ix_appt_vehicle_slot_status",
            ),
            models.Index(
                fields=["slot", "status"],
                name="ix_appt_slot_status",
            ),
        ]
        verbose_name = "Lịch hẹn"
        verbose_name_plural = "Lịch hẹn"

    def __str__(self):
        return f"Lịch #{self.pk} - {self.vehicle.plate_normalized} ({self.status})"

    def can_cancel(self, user):
        """Check if user can cancel this appointment."""
        from django.utils import timezone

        if self.status not in (self.STATUS_PENDING, self.STATUS_CONFIRMED):
            return False
        if self.slot.start_at <= timezone.now():
            return False
        return True

    def is_effective(self):
        """Pending or Confirmed = still counts."""
        return self.status in (self.STATUS_PENDING, self.STATUS_CONFIRMED)
