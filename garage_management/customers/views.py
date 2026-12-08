"""
customers/views.py – Views cho quản lý thông tin khách hàng và phương tiện (US-05).
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render

from accounts.permissions import require_manager
from garage_management.api_utils import BusinessError

from .forms import CustomerProfileUpdateForm, VehicleForm
from .models import CustomerProfile, Vehicle
from .selectors import (
    get_all_customers,
    get_customer_by_id_for_actor,
    get_vehicle_by_id_for_actor,
    get_vehicles_for_actor,
)
from .services import (
    add_vehicle,
    deactivate_vehicle,
    send_maintenance_reminder,
    update_customer_profile,
    update_vehicle,
)


@require_manager
def customer_list_view(request):
    """
    Danh sách khách hàng dành cho Quản lý (manager) và Admin (superuser).
    Quản lý và Admin đều có quyền xem/tra cứu thông tin khách hàng;
    chỉ Admin mới có quyền chỉnh sửa thông tin khách hàng.
    """
    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "").strip()
    customer_type = request.GET.get("customer_type", "").strip()

    customers = get_all_customers(q=q, status=status, customer_type=customer_type)
    paginator = Paginator(customers, 20)
    page = paginator.get_page(request.GET.get("page"))

    total_customers = CustomerProfile.objects.count()
    active_customers = CustomerProfile.objects.filter(is_active=True).count()
    registered_customers = CustomerProfile.objects.filter(user__isnull=False).count()
    walkin_customers = CustomerProfile.objects.filter(user__isnull=True).count()

    return render(request, "customers/customer_list.html", {
        "page": page,
        "q": q,
        "status": status,
        "customer_type": customer_type,
        "total_customers": total_customers,
        "active_customers": active_customers,
        "registered_customers": registered_customers,
        "walkin_customers": walkin_customers,
        "can_edit_customer": request.user.is_superuser,
    })


@require_manager
def customer_detail_view(request, pk):
    """
    Xem chi tiết thông tin khách hàng, danh sách xe và lịch sử sửa chữa.
    Cả Quản lý và Admin đều truy cập được.
    """
    from appointments.models import Appointment

    customer = get_customer_by_id_for_actor(request.user, pk)
    if customer is None:
        messages.error(request, "Không tìm thấy hồ sơ khách hàng.")
        return redirect("customers:customer_list")

    vehicles = customer.vehicles.all().order_by("-id")
    repair_orders = (
        customer.repair_orders
        .select_related("vehicle")
        .order_by("-received_at")
    )
    appointments = (
        Appointment.objects
        .filter(vehicle__customer=customer)
        .select_related("vehicle", "slot")
        .order_by("-created_at")[:10]
    )

    return render(request, "customers/customer_detail.html", {
        "customer": customer,
        "vehicles": vehicles,
        "repair_orders": repair_orders,
        "appointments": appointments,
        "can_edit_customer": request.user.is_superuser,
    })


@require_manager
def customer_update_view(request, pk):
    """
    Thay đổi thông tin khách hàng.
    CHỈ Admin (is_superuser=True) mới được phép thay đổi thông tin khách hàng.
    Quản lý (manager thường) không được phép thay đổi.
    """
    customer = get_customer_by_id_for_actor(request.user, pk)
    if customer is None:
        messages.error(request, "Không tìm thấy hồ sơ khách hàng.")
        return redirect("customers:customer_list")

    if not request.user.is_superuser:
        messages.error(
            request,
            "Chỉ Admin mới có quyền thay đổi thông tin khách hàng. Quản lý chỉ có quyền xem và tra cứu."
        )
        return redirect("customers:customer_detail", pk=customer.pk)

    form = CustomerProfileUpdateForm(request.POST or None, instance=customer)
    if request.method == "POST" and form.is_valid():
        try:
            update_customer_profile(
                actor=request.user,
                customer_id=customer.pk,
                full_name=form.cleaned_data["full_name"],
                phone=form.cleaned_data["phone"],
                address=form.cleaned_data["address"],
                is_active=form.cleaned_data["is_active"],
            )
            messages.success(request, f"Đã cập nhật thông tin khách hàng {customer.full_name} thành công.")
            return redirect("customers:customer_detail", pk=customer.pk)
        except BusinessError as e:
            messages.error(request, e.message)

    return render(request, "customers/customer_form.html", {
        "form": form,
        "customer": customer,
        "action": "Cập nhật",
    })


@login_required
def vehicle_list_view(request):
    """US-05: Danh sách xe theo phạm vi người dùng."""
    vehicles = get_vehicles_for_actor(request.user)
    paginator = Paginator(vehicles, 20)
    page = paginator.get_page(request.GET.get("page"))
    return render(request, "customers/vehicle_list.html", {"page": page})


@login_required
def vehicle_create_view(request):
    """US-05: Khách thêm xe mới."""
    # Chỉ customer hoặc manager
    if request.user.role not in ("customer", "manager"):
        messages.error(request, "Bạn không có quyền thêm xe.")
        return redirect("customers:vehicle_list")

    form = VehicleForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            # Lấy customer_profile đúng phạm vi
            if request.user.role == "customer":
                if not hasattr(request.user, "customer_profile"):
                    messages.error(request, "Tài khoản chưa có hồ sơ khách hàng.")
                    return redirect("customers:vehicle_list")
                customer_profile = request.user.customer_profile
            else:
                # Manager tạo xe: cần chọn khách (giản lược: tạo cho chính mình không áp dụng)
                messages.error(request, "Manager hãy dùng màn hình quản lý để thêm xe.")
                return redirect("customers:vehicle_list")

            vehicle = add_vehicle(
                actor=request.user,
                customer_profile=customer_profile,
                plate_raw=form.cleaned_data["plate_raw"],
                brand=form.cleaned_data["brand"],
                model=form.cleaned_data["model"],
                manufacture_year=form.cleaned_data["manufacture_year"],
            )
            messages.success(request, f"Đã thêm xe {vehicle.plate_normalized}.")
            return redirect("customers:vehicle_list")
        except BusinessError as e:
            messages.error(request, e.message)

    return render(request, "customers/vehicle_form.html", {"form": form, "action": "Thêm xe"})


@login_required
def vehicle_update_view(request, pk):
    """US-05: Sửa thông tin xe."""
    vehicle = get_vehicle_by_id_for_actor(request.user, pk)
    if vehicle is None:
        messages.error(request, "Không tìm thấy xe hoặc bạn không có quyền.")
        return redirect("customers:vehicle_list")

    form = VehicleForm(request.POST or None, instance=vehicle)
    if request.method == "POST" and form.is_valid():
        try:
            update_vehicle(
                actor=request.user,
                vehicle_id=vehicle.pk,
                brand=form.cleaned_data["brand"],
                model=form.cleaned_data["model"],
                manufacture_year=form.cleaned_data["manufacture_year"],
            )
            messages.success(request, "Cập nhật thông tin xe thành công.")
            return redirect("customers:vehicle_list")
        except BusinessError as e:
            messages.error(request, e.message)

    return render(request, "customers/vehicle_form.html", {
        "form": form,
        "vehicle": vehicle,
        "action": "Cập nhật",
    })


@login_required
def vehicle_detail_view(request, pk):
    """Xem chi tiết xe và lịch sử sửa chữa."""
    vehicle = get_vehicle_by_id_for_actor(request.user, pk)
    if vehicle is None:
        messages.error(request, "Không tìm thấy xe.")
        return redirect("customers:vehicle_list")

    repair_orders = vehicle.repair_orders.select_related("customer").order_by("-received_at")
    return render(request, "customers/vehicle_detail.html", {
        "vehicle": vehicle,
        "repair_orders": repair_orders,
    })


@require_manager
def vehicle_remind_maintenance_view(request, pk):
    """Quản lý gửi thông báo nhắc lịch bảo dưỡng định kỳ (In-App + Email) cho chủ xe."""
    if request.method == "POST":
        try:
            veh = send_maintenance_reminder(actor=request.user, vehicle_id=pk)
            messages.success(
                request,
                f"Đã gửi thông báo nhắc bảo dưỡng định kỳ (Chuông + Email) cho chủ xe {veh.plate_normalized} ({veh.customer.full_name})."
            )
        except BusinessError as e:
            messages.error(request, e.message)
    return redirect(request.POST.get("next") or "customers:vehicle_detail", pk=pk)

