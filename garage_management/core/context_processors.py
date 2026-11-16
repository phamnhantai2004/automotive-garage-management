"""
core/context_processors.py – Cung cấp danh sách thông báo hình chuông cho mọi trang.
"""

from django.urls import reverse

from .models import Notification


def _ensure_initial_notifications(user):
    """
    Nếu người dùng chưa có thông báo nào trong bảng Notification,
    tự động tổng hợp các mục đang cần xử lý hiện có để hiển thị ngay trong chuông thông báo.
    """
    if Notification.objects.filter(recipient=user).exists():
        return

    try:
        if user.role == "manager" or user.is_superuser:
            from appointments.models import Appointment
            from workshop.models import RepairOrder

            for appt in Appointment.objects.filter(status="PENDING").select_related("vehicle")[:5]:
                Notification.objects.create(
                    recipient=user,
                    title=f"Lịch hẹn #{appt.pk} chờ xác nhận",
                    message=f"Xe {appt.vehicle.plate_normalized}: {appt.need[:60]}",
                    link=reverse("appointments:appointment_detail", args=[appt.pk]),
                    icon="bi-calendar2-check-fill",
                    color="warning",
                )
            for order in RepairOrder.objects.exclude(status__in=["DELIVERED", "CANCELLED"]).select_related("vehicle")[:5]:
                Notification.objects.create(
                    recipient=user,
                    title=f"Phiếu {order.code} – {order.get_status_display()}",
                    message=f"Xe {order.vehicle.plate_normalized}: {order.request[:60]}",
                    link=reverse("workshop:order_detail", args=[order.pk]),
                    icon="bi-file-earmark-medical-fill",
                    color="primary",
                )

        elif user.role == "technician":
            from workshop.selectors import get_tasks_for_technician

            for task in get_tasks_for_technician(user)[:5]:
                Notification.objects.create(
                    recipient=user,
                    title=f"Công việc được giao ({task.get_kind_display()})",
                    message=f"Xe {task.order.vehicle.plate_normalized} (Phiếu {task.order.code}): {task.description[:60]}",
                    link=reverse("workshop:task_detail", args=[task.pk]),
                    icon="bi-tools",
                    color="info",
                )

        elif user.role == "customer" and hasattr(user, "customer_profile"):
            from quotations.models import Quotation
            from workshop.models import RepairOrder

            profile = user.customer_profile
            for quote in Quotation.objects.filter(order__customer=profile, status="PENDING").select_related("order__vehicle")[:5]:
                Notification.objects.create(
                    recipient=user,
                    title=f"Báo giá #{quote.pk} chờ bạn duyệt",
                    message=f"Xe {quote.order.vehicle.plate_normalized} (Phiếu {quote.order.code}) cần xác nhận chi phí.",
                    link=reverse("quotations:quotation_detail", args=[quote.pk]),
                    icon="bi-receipt-cutoff",
                    color="warning",
                )
            for order in RepairOrder.objects.filter(customer=profile).exclude(status__in=["DELIVERED", "CANCELLED"]).select_related("vehicle")[:3]:
                Notification.objects.create(
                    recipient=user,
                    title=f"Tiến độ xe {order.vehicle.plate_normalized}: {order.get_status_display()}",
                    message=f"Phiếu sửa chữa {order.code} đang được xử lý tại gara.",
                    link=reverse("workshop:order_detail", args=[order.pk]),
                    icon="bi-car-front-fill",
                    color="primary",
                )
    except Exception:
        pass


def notifications_context(request):
    """Context processor truyền danh sách thông báo và số thông báo chưa đọc."""
    if not hasattr(request, "user") or not request.user.is_authenticated:
        return {}

    _ensure_initial_notifications(request.user)

    qs = Notification.objects.filter(recipient=request.user).order_by("-created_at", "-id")
    unread_count = qs.filter(is_read=False).count()
    recent_notifications = list(qs[:10])

    extra = {
        "user_notifications": recent_notifications,
        "unread_notifications_count": unread_count,
    }

    if request.user.role == "manager" or request.user.is_superuser:
        try:
            from appointments.models import Appointment
            extra["pending_appointments_count"] = Appointment.objects.filter(status="PENDING").count()
        except Exception:
            extra["pending_appointments_count"] = 0

    return extra

