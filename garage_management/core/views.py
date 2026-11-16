"""
core/views.py – Trang chủ và dashboard theo vai trò.
"""

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .models import Notification


def home_view(request):
    """Trang chủ - chuyển hướng tùy vai trò."""
    if request.user.is_authenticated:
        return redirect(_get_dashboard_url(request.user))
    return render(request, "core/home.html")


@login_required
def dashboard_customer_view(request):
    """Dashboard cho khách hàng."""
    from appointments.selectors import get_appointments_for_actor
    from customers.selectors import get_vehicles_for_actor
    from workshop.models import RepairOrder

    vehicles = get_vehicles_for_actor(request.user)[:5]
    appointments = get_appointments_for_actor(request.user).exclude(
        status__in=["CANCELLED", "NO_SHOW"]
    )[:5]

    orders = []
    if hasattr(request.user, "customer_profile"):
        orders = (
            RepairOrder.objects
            .filter(customer=request.user.customer_profile)
            .select_related("vehicle")
            .order_by("-received_at")[:5]
        )

    return render(request, "core/dashboard_customer.html", {
        "vehicles": vehicles,
        "appointments": appointments,
        "orders": orders,
    })


@login_required
def dashboard_technician_view(request):
    """Dashboard cho kỹ thuật viên - danh sách việc được giao & danh mục công việc đã thực hiện."""
    from workshop.selectors import (
        get_completed_tasks_for_technician,
        get_tasks_for_technician,
    )

    active_qs = get_tasks_for_technician(request.user)
    completed_qs = get_completed_tasks_for_technician(request.user)

    todo_count = active_qs.filter(status="TODO").count()
    in_progress_count = active_qs.filter(status="IN_PROGRESS").count()
    completed_count = completed_qs.count()

    return render(request, "core/dashboard_technician.html", {
        "my_tasks": active_qs[:15],
        "completed_tasks": completed_qs[:15],
        "todo_count": todo_count,
        "in_progress_count": in_progress_count,
        "completed_count": completed_count,
    })


@login_required
def dashboard_manager_view(request):
    """Dashboard cho quản lý - tổng quan hệ thống."""
    from django.db.models import Sum
    from appointments.models import Appointment
    from payments.models import Payment
    from workshop.models import RepairOrder

    today = timezone.now().date()
    month_start = today.replace(day=1)

    pending_appointments = Appointment.objects.filter(status="PENDING").count()
    active_orders = RepairOrder.objects.exclude(
        status__in=["DELIVERED", "CANCELLED"]
    ).count()
    todays_confirmed = Appointment.objects.filter(
        slot__start_at__date=today,
        status="CONFIRMED"
    ).count()

    month_revenue = (
        Payment.objects
        .filter(paid_at__date__gte=month_start)
        .aggregate(total=Sum("amount"))["total"] or 0
    )

    recent_orders = (
        RepairOrder.objects
        .select_related("vehicle__customer")
        .order_by("-received_at")[:5]
    )

    recent_appointments = (
        Appointment.objects
        .select_related("vehicle__customer", "slot")
        .order_by("-created_at")[:5]
    )

    return render(request, "core/dashboard_manager.html", {
        "pending_appointments": pending_appointments,
        "active_orders": active_orders,
        "todays_confirmed": todays_confirmed,
        "month_revenue": month_revenue,
        "recent_orders": recent_orders,
        "recent_appointments": recent_appointments,
    })


def _get_dashboard_url(user):
    from django.urls import reverse
    if user.role == "manager":
        return reverse("core:dashboard_manager")
    elif user.role == "technician":
        return reverse("core:dashboard_technician")
    return reverse("core:dashboard_customer")


@login_required
def notification_go_view(request, pk):
    """Đánh dấu thông báo đã đọc và chuyển hướng đến mục đích tương ứng."""
    notif = get_object_or_404(Notification, pk=pk, recipient=request.user)
    if not notif.is_read:
        notif.is_read = True
        notif.save(update_fields=["is_read"])
    target = notif.link or "/"
    return redirect(target)


@login_required
def notification_mark_all_read_view(request):
    """Đánh dấu tất cả thông báo của người dùng là đã đọc."""
    if request.method == "POST":
        Notification.objects.filter(recipient=request.user, is_read=False).update(is_read=True)
    referer = request.META.get("HTTP_REFERER")
    if referer:
        return redirect(referer)
    return redirect("core:notification_list")


@login_required
def notification_list_view(request):
    """Danh sách toàn bộ thông báo của người dùng."""
    qs = Notification.objects.filter(recipient=request.user).order_by("-created_at", "-id")
    paginator = Paginator(qs, 25)
    page = paginator.get_page(request.GET.get("page"))
    return render(request, "core/notification_list.html", {"page": page})
