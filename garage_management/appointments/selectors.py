"""
appointments/selectors.py – Truy vấn lịch hẹn theo phạm vi người dùng.
"""

from django.utils import timezone

from .models import Appointment, AppointmentSlot


def get_appointments_for_actor(actor, date=None, status=None):
    """Trả về lịch hẹn trong phạm vi actor."""
    qs = Appointment.objects.select_related("vehicle", "slot", "created_by").order_by("-created_at")

    if actor.role == "customer":
        if hasattr(actor, "customer_profile"):
            qs = qs.filter(vehicle__customer=actor.customer_profile)
        else:
            return qs.none()
    # manager và technician xem được tất cả

    if date:
        qs = qs.filter(slot__start_at__date=date)
    if status:
        qs = qs.filter(status=status)

    return qs


def get_appointment_by_id_for_actor(actor, appointment_id):
    """Lấy lịch hẹn theo ID trong phạm vi actor."""
    try:
        return get_appointments_for_actor(actor).get(pk=appointment_id)
    except Appointment.DoesNotExist:
        return None


def get_available_slots():
    """Trả về các khung giờ còn mở trong tương lai."""
    return AppointmentSlot.objects.filter(
        start_at__gt=timezone.now(),
        is_open=True,
    ).order_by("start_at")
