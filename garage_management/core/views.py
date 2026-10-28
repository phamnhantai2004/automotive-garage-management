"""
core/views.py – Trang chủ và dashboard theo vai trò.
"""

from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils import timezone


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
    """Dashboard cho kỹ thuật viên - danh sách việc được giao."""
    from workshop.selectors import get_tasks_for_technician

    my_tasks = get_tasks_for_technician(request.user)[:10]
    return render(request, "core/dashboard_technician.html", {
        "my_tasks": my_tasks,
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

    return render(request, "core/dashboard_manager.html", {
        "pending_appointments": pending_appointments,
        "active_orders": active_orders,
        "todays_confirmed": todays_confirmed,
        "month_revenue": month_revenue,
        "recent_orders": recent_orders,
    })


def _get_dashboard_url(user):
    from django.urls import reverse
    if user.role == "manager":
        return reverse("core:dashboard_manager")
    elif user.role == "technician":
        return reverse("core:dashboard_technician")
    return reverse("core:dashboard_customer")
