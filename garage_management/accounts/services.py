"""
accounts/services.py – Business logic cho tài khoản.
Không nhận role từ dữ liệu client; actor từ request.user.
"""

from django.contrib.auth import update_session_auth_hash
from django.db import transaction

from garage_management.api_utils import BusinessError

from .models import User


@transaction.atomic
def register_customer(*, full_name, phone, email, password):
    """
    Đăng ký tài khoản khách hàng mới.
    Tạo User + CustomerProfile trong cùng transaction.
    Không nhận role từ client.
    """
    from customers.models import CustomerProfile

    email = email.strip().lower()
    if User.objects.filter(email=email).exists():
        raise BusinessError("Email đã được đăng ký.", code="EMAIL_TAKEN")

    user = User.objects.create_user(
        email=email,
        password=password,
        full_name=full_name,
        phone=phone,
        role=User.ROLE_CUSTOMER,
    )

    CustomerProfile.objects.create(
        user=user,
        full_name=full_name,
        phone=phone,
    )

    return user


@transaction.atomic
def create_technician(*, actor, full_name, phone, email, initial_password):
    """
    Manager tạo tài khoản kỹ thuật viên.
    must_change_password=True để bắt buộc đổi mật khẩu lần đầu.
    """
    if actor.role != User.ROLE_MANAGER:
        raise BusinessError("Chỉ quản lý mới có thể tạo tài khoản kỹ thuật viên.", code="FORBIDDEN", status=403)

    email = email.strip().lower()
    if User.objects.filter(email=email).exists():
        raise BusinessError("Email đã được sử dụng.", code="EMAIL_TAKEN")

    user = User.objects.create_user(
        email=email,
        password=initial_password,
        full_name=full_name,
        phone=phone,
        role=User.ROLE_TECHNICIAN,
        must_change_password=True,
    )
    return user


@transaction.atomic
def update_technician(*, actor, technician_id, full_name, phone, is_active):
    """
    Manager cập nhật thông tin kỹ thuật viên.
    Không xóa lịch sử; chỉ cập nhật is_active khi khóa.
    """
    if actor.role != User.ROLE_MANAGER:
        raise BusinessError("Chỉ quản lý mới có thể cập nhật kỹ thuật viên.", code="FORBIDDEN", status=403)

    try:
        tech = User.objects.get(pk=technician_id, role=User.ROLE_TECHNICIAN)
    except User.DoesNotExist:
        raise BusinessError("Không tìm thấy kỹ thuật viên.", code="NOT_FOUND", status=404)

    tech.full_name = full_name
    tech.phone = phone
    tech.is_active = is_active
    tech.save(update_fields=["full_name", "phone", "is_active"])
    return tech


def update_profile(*, actor, full_name, phone):
    """Cập nhật thông tin cá nhân."""
    actor.full_name = full_name
    actor.phone = phone
    actor.save(update_fields=["full_name", "phone"])

    # Sync customer profile if exists
    if hasattr(actor, "customer_profile"):
        profile = actor.customer_profile
        profile.full_name = full_name
        profile.phone = phone
        profile.save(update_fields=["full_name", "phone"])

    return actor


@transaction.atomic
def change_password(*, user, current_password, new_password, request=None):
    """
    Đổi mật khẩu với xác nhận mật khẩu cũ.
    Xóa cờ must_change_password sau khi đổi thành công.
    """
    if not user.check_password(current_password):
        raise BusinessError("Mật khẩu hiện tại không đúng.", code="WRONG_PASSWORD")

    user.set_password(new_password)
    user.must_change_password = False
    user.save(update_fields=["password", "must_change_password"])

    if request is not None:
        update_session_auth_hash(request, user)

    return user
