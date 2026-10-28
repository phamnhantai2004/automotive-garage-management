"""
customers/views.py – Views cho xe khách hàng (US-05).
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render

from garage_management.api_utils import BusinessError

from .forms import VehicleForm
from .models import Vehicle
from .selectors import get_vehicle_by_id_for_actor, get_vehicles_for_actor
from .services import add_vehicle, deactivate_vehicle, update_vehicle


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
