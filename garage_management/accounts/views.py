"""
accounts/views.py – Views cho xác thực và tài khoản.
"""

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from garage_management.api_utils import BusinessError

from .forms import (
    ChangePasswordForm,
    LoginForm,
    ProfileUpdateForm,
    RegisterCustomerForm,
    TechnicianCreateForm,
    TechnicianUpdateForm,
)
from .models import User
from .permissions import require_manager
from .selectors import get_all_technicians, get_technician_by_id
from .services import (
    change_password,
    create_technician,
    register_customer,
    update_profile,
    update_technician,
)


def register_view(request):
    """US-01: Đăng ký tài khoản khách hàng."""
    if request.user.is_authenticated:
        return redirect("core:home")

    form = RegisterCustomerForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            register_customer(
                full_name=form.cleaned_data["full_name"],
                phone=form.cleaned_data["phone"],
                email=form.cleaned_data["email"],
                password=form.cleaned_data["password"],
            )
            messages.success(request, "Đăng ký thành công! Vui lòng đăng nhập.")
            return redirect("accounts:login")
        except BusinessError as e:
            messages.error(request, e.message)

    return render(request, "accounts/register.html", {"form": form})


def login_view(request):
    """US-02: Đăng nhập."""
    if request.user.is_authenticated:
        return redirect(_get_dashboard_url(request.user))

    next_url = request.GET.get("next", "")
    form = LoginForm(request.POST or None, initial={"next": next_url})

    if request.method == "POST" and form.is_valid():
        user = form.cleaned_data["user"]
        login(request, user)
        messages.success(request, f"Chào mừng {user.full_name}!")

        # Safe redirect
        next_param = form.cleaned_data.get("next") or next_url
        if next_param and next_param.startswith("/") and not next_param.startswith("//"):
            return redirect(next_param)
        return redirect(_get_dashboard_url(user))

    return render(request, "accounts/login.html", {"form": form})


def logout_view(request):
    """US-02: Đăng xuất (POST only)."""
    if request.method == "POST":
        logout(request)
        messages.info(request, "Đã đăng xuất.")
    return redirect("accounts:login")


@login_required
def profile_view(request):
    """US-03: Xem và cập nhật thông tin cá nhân."""
    form = ProfileUpdateForm(request.POST or None, instance=request.user)

    if request.method == "POST" and form.is_valid():
        try:
            update_profile(
                actor=request.user,
                full_name=form.cleaned_data["full_name"],
                phone=form.cleaned_data["phone"],
            )
            messages.success(request, "Cập nhật thành công.")
            return redirect("accounts:profile")
        except BusinessError as e:
            messages.error(request, e.message)

    return render(request, "accounts/profile.html", {"form": form})


@login_required
def change_password_view(request):
    """US-02/03: Đổi mật khẩu (yêu cầu mật khẩu hiện tại)."""
    form = ChangePasswordForm(request.user, request.POST or None)

    if request.method == "POST" and form.is_valid():
        try:
            change_password(
                user=request.user,
                current_password=form.cleaned_data["current_password"],
                new_password=form.cleaned_data["new_password"],
                request=request,
            )
            messages.success(request, "Đổi mật khẩu thành công.")
            next_url = request.GET.get("next")
            if next_url and next_url.startswith("/") and not next_url.startswith("//"):
                return redirect(next_url)
            return redirect("accounts:profile")
        except BusinessError as e:
            messages.error(request, e.message)

    return render(request, "accounts/change_password.html", {
        "form": form,
        "forced": request.user.must_change_password,
    })


@require_manager
def technician_list_view(request):
    """US-04: Danh sách kỹ thuật viên."""
    technicians = get_all_technicians()
    paginator = Paginator(technicians, 20)
    page = paginator.get_page(request.GET.get("page"))
    return render(request, "accounts/technician_list.html", {"page": page})


@require_manager
def technician_create_view(request):
    """US-04: Tạo tài khoản kỹ thuật viên."""
    form = TechnicianCreateForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        try:
            tech = create_technician(
                actor=request.user,
                full_name=form.cleaned_data["full_name"],
                phone=form.cleaned_data["phone"],
                email=form.cleaned_data["email"],
                initial_password=form.cleaned_data["initial_password"],
            )
            messages.success(request, f"Đã tạo tài khoản kỹ thuật viên {tech.full_name}.")
            return redirect("accounts:technician_list")
        except BusinessError as e:
            messages.error(request, e.message)

    return render(request, "accounts/technician_form.html", {"form": form, "action": "Tạo mới"})


@require_manager
def technician_update_view(request, pk):
    """US-04: Cập nhật / khóa kỹ thuật viên."""
    tech = get_object_or_404(User, pk=pk, role=User.ROLE_TECHNICIAN)
    form = TechnicianUpdateForm(request.POST or None, instance=tech)

    if request.method == "POST" and form.is_valid():
        try:
            update_technician(
                actor=request.user,
                technician_id=tech.pk,
                full_name=form.cleaned_data["full_name"],
                phone=form.cleaned_data["phone"],
                is_active=form.cleaned_data["is_active"],
            )
            messages.success(request, f"Đã cập nhật {tech.full_name}.")
            return redirect("accounts:technician_list")
        except BusinessError as e:
            messages.error(request, e.message)

    return render(request, "accounts/technician_form.html", {
        "form": form,
        "tech": tech,
        "action": "Cập nhật",
    })


def _get_dashboard_url(user):
    """Trả về URL dashboard tương ứng với vai trò."""
    if user.role == User.ROLE_MANAGER:
        return reverse("core:dashboard_manager")
    elif user.role == User.ROLE_TECHNICIAN:
        return reverse("core:dashboard_technician")
    return reverse("core:dashboard_customer")
