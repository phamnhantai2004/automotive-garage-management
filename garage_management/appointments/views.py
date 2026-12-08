"""
appointments/views.py – Views cho lịch hẹn (US-07, 08, 09).
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render

from accounts.permissions import require_manager
from customers.selectors import get_vehicles_for_actor
from garage_management.api_utils import BusinessError

from .forms import AppointmentFilterForm, BookAppointmentForm, CancelAppointmentForm
from .models import Appointment
from .selectors import get_appointment_by_id_for_actor, get_appointments_for_actor
from .services import (
    book_appointment,
    cancel_appointment,
    confirm_appointment,
    ensure_upcoming_slots,
    mark_no_show,
)


@login_required
def appointment_list_view(request):
    """Danh sách lịch hẹn theo phạm vi người dùng với lọc."""
    filter_form = AppointmentFilterForm(request.GET or None)
    date = None
    status = None
    if filter_form.is_valid():
        date = filter_form.cleaned_data.get("date")
        status = filter_form.cleaned_data.get("status") or None

    appointments = get_appointments_for_actor(request.user, date=date, status=status)
    paginator = Paginator(appointments, 20)
    page = paginator.get_page(request.GET.get("page"))

    return render(request, "appointments/appointment_list.html", {
        "page": page,
        "filter_form": filter_form,
    })


@login_required
def appointment_book_view(request):
    """US-07: Đặt lịch hẹn."""
    if request.user.role not in ("customer",):
        messages.error(request, "Chỉ khách hàng mới có thể đặt lịch.")
        return redirect("appointments:appointment_list")

    # Customer chọn xe
    vehicles = get_vehicles_for_actor(request.user).filter(is_active=True)
    vehicle_id = request.GET.get("vehicle_id") or request.POST.get("vehicle_id")
    selected_vehicle = None

    if vehicle_id:
        try:
            selected_vehicle = vehicles.get(pk=vehicle_id)
        except Exception:
            messages.error(request, "Không tìm thấy xe.")
            return redirect("appointments:appointment_list")

        if selected_vehicle.is_in_workshop:
            active_order = selected_vehicle.active_repair_order
            messages.warning(
                request,
                f"Xe {selected_vehicle.plate_normalized} hiện đang sửa tại gara "
                f"(Mã phiếu: {active_order.code} – {active_order.get_status_display()}). "
                "Bạn không thể chọn đặt dịch vụ sửa xe cho phương tiện này."
            )
            return redirect("appointments:appointment_book")

    if not selected_vehicle:
        return render(request, "appointments/select_vehicle.html", {"vehicles": vehicles})

    ensure_upcoming_slots(days=7, default_capacity=3)

    form = BookAppointmentForm(selected_vehicle, request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            appt = book_appointment(
                actor=request.user,
                vehicle=selected_vehicle,
                slot_id=form.cleaned_data["slot"].pk,
                need=form.cleaned_data["need"],
            )
            messages.success(request, f"Đã đặt lịch thành công! Mã lịch #{appt.pk}.")
            return redirect("appointments:appointment_detail", pk=appt.pk)
        except BusinessError as e:
            messages.error(request, e.message)

    return render(request, "appointments/appointment_book.html", {
        "form": form,
        "vehicle": selected_vehicle,
        "available_slots": form.fields["slot"].queryset,
    })


@login_required
def appointment_detail_view(request, pk):
    """Chi tiết lịch hẹn."""
    appt = get_appointment_by_id_for_actor(request.user, pk)
    if appt is None:
        messages.error(request, "Không tìm thấy lịch hẹn.")
        return redirect("appointments:appointment_list")
    return render(request, "appointments/appointment_detail.html", {"appt": appt})


@login_required
def appointment_cancel_view(request, pk):
    """US-09: Hủy lịch hẹn."""
    appt = get_appointment_by_id_for_actor(request.user, pk)
    if appt is None:
        messages.error(request, "Không tìm thấy lịch hẹn.")
        return redirect("appointments:appointment_list")

    form = CancelAppointmentForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            cancel_appointment(
                actor=request.user,
                appointment_id=appt.pk,
                reason=form.cleaned_data["reason"],
            )
            messages.success(request, "Đã hủy lịch hẹn.")
            return redirect("appointments:appointment_list")
        except BusinessError as e:
            messages.error(request, e.message)

    return render(request, "appointments/appointment_cancel.html", {
        "appt": appt,
        "form": form,
    })


@require_manager
def appointment_confirm_view(request, pk):
    """US-08: Manager xác nhận lịch hẹn."""
    if request.method == "POST":
        try:
            appt = confirm_appointment(actor=request.user, appointment_id=pk)
            messages.success(request, f"Đã xác nhận lịch #{appt.pk}.")
        except BusinessError as e:
            messages.error(request, e.message)
    return redirect("appointments:appointment_detail", pk=pk)


@require_manager
def appointment_noshow_view(request, pk):
    """US-08: Manager đánh dấu không đến."""
    if request.method == "POST":
        try:
            mark_no_show(actor=request.user, appointment_id=pk)
            messages.success(request, "Đã đánh dấu không đến.")
        except BusinessError as e:
            messages.error(request, e.message)
    return redirect("appointments:appointment_detail", pk=pk)


@require_manager
def appointment_manage_view(request):
    """Màn hình quản lý tất cả lịch hẹn cho manager."""
    filter_form = AppointmentFilterForm(request.GET or None)
    date = None
    status = None
    if filter_form.is_valid():
        date = filter_form.cleaned_data.get("date")
        status = filter_form.cleaned_data.get("status") or None

    appointments = get_appointments_for_actor(request.user, date=date, status=status)
    paginator = Paginator(appointments, 30)
    page = paginator.get_page(request.GET.get("page"))

    return render(request, "appointments/appointment_manage.html", {
        "page": page,
        "filter_form": filter_form,
    })
