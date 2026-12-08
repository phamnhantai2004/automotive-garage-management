"""
customers/services.py – Business logic cho xe và hồ sơ.
"""

from django.db import transaction

from garage_management.api_utils import BusinessError

from .models import CustomerProfile, Vehicle


@transaction.atomic
def add_vehicle(*, actor, customer_profile, plate_raw, brand, model, manufacture_year):
    """
    Khách hàng thêm xe mới vào hồ sơ.
    - plate_normalized duy nhất trong toàn bộ hệ thống.
    - Lấy customer_profile từ phạm vi đã kiểm tra (actor.customer_profile).
    """
    normalized = Vehicle.normalize_plate(plate_raw)
    if not normalized:
        raise BusinessError("Biển số không hợp lệ.", code="INVALID_PLATE")

    if Vehicle.objects.filter(plate_normalized=normalized).exists():
        raise BusinessError(
            f"Biển số {normalized} đã tồn tại trong hệ thống.",
            code="PLATE_TAKEN",
        )

    vehicle = Vehicle.objects.create(
        customer=customer_profile,
        plate_normalized=normalized,
        brand=brand,
        model=model,
        manufacture_year=manufacture_year,
        is_active=True,
    )
    return vehicle


@transaction.atomic
def update_vehicle(*, actor, vehicle_id, brand, model, manufacture_year):
    """
    Cập nhật thông tin xe (không đổi biển số/sô km lịch sử).
    - Chỉ chủ xe hoặc manager mới cập nhật được.
    """
    vehicle = _get_vehicle_for_actor(actor, vehicle_id)
    vehicle.brand = brand
    vehicle.model = model
    vehicle.manufacture_year = manufacture_year
    vehicle.save(update_fields=["brand", "model", "manufacture_year"])
    return vehicle


def deactivate_vehicle(*, actor, vehicle_id):
    """Ngừng sử dụng xe (is_active=False), không xóa."""
    vehicle = _get_vehicle_for_actor(actor, vehicle_id)
    vehicle.is_active = False
    vehicle.save(update_fields=["is_active"])
    return vehicle


def _get_vehicle_for_actor(actor, vehicle_id):
    """Lấy xe theo actor - kiểm tra phạm vi quyền."""
    try:
        vehicle = Vehicle.objects.select_related("customer").get(pk=vehicle_id)
    except Vehicle.DoesNotExist:
        raise BusinessError("Không tìm thấy xe.", code="NOT_FOUND", status=404)

    if actor.role == "manager" or getattr(actor, "is_superuser", False):
        return vehicle

    # Customer chỉ thao tác xe của mình
    if not hasattr(actor, "customer_profile") or vehicle.customer_id != actor.customer_profile.id:
        raise BusinessError("Bạn không có quyền thao tác xe này.", code="FORBIDDEN", status=403)

    return vehicle


@transaction.atomic
def update_customer_profile(*, actor, customer_id, full_name, phone, address="", is_active=True):
    """
    Cập nhật thông tin hồ sơ khách hàng.
    Quy tắc phân quyền:
    - Quản lý (manager) và Admin đều xem/quản lý danh sách khách hàng.
    - CHỈ Admin (actor.is_superuser == True) mới có quyền thay đổi thông tin khách hàng.
    """
    if not getattr(actor, "is_superuser", False):
        raise BusinessError(
            "Chỉ Admin mới có quyền thay đổi thông tin khách hàng.",
            code="FORBIDDEN",
            status=403,
        )

    try:
        profile = CustomerProfile.objects.select_related("user").select_for_update().get(pk=customer_id)
    except CustomerProfile.DoesNotExist:
        raise BusinessError("Không tìm thấy hồ sơ khách hàng.", code="NOT_FOUND", status=404)

    full_name = full_name.strip()
    phone = phone.strip()
    address = (address or "").strip()

    if not full_name:
        raise BusinessError("Họ và tên khách hàng không được để trống.", code="INVALID_NAME")
    if not phone:
        raise BusinessError("Số điện thoại không được để trống.", code="INVALID_PHONE")

    profile.full_name = full_name
    profile.phone = phone
    profile.address = address
    profile.is_active = bool(is_active)
    profile.save(update_fields=["full_name", "phone", "address", "is_active"])

    # Đồng bộ với tài khoản User liên kết (nếu có)
    if profile.user_id:
        user = profile.user
        user.full_name = full_name
        user.phone = phone
        user.is_active = bool(is_active)
        user.save(update_fields=["full_name", "phone", "is_active"])

    return profile


def send_maintenance_reminder(*, actor, vehicle_id):
    """
    Gửi thông báo nhắc bảo dưỡng định kỳ (Chuông thông báo + Email) cho chủ xe.
    """
    from django.urls import reverse
    from core.services import notify_user, send_system_email

    if actor.role != "manager" and not getattr(actor, "is_superuser", False):
        raise BusinessError("Chỉ quản lý mới có quyền gửi nhắc bảo dưỡng.", code="FORBIDDEN", status=403)

    try:
        vehicle = Vehicle.objects.select_related("customer__user").get(pk=vehicle_id)
    except Vehicle.DoesNotExist:
        raise BusinessError("Không tìm thấy xe.", code="NOT_FOUND", status=404)

    next_odo_str = f"{vehicle.next_service_odometer:,} km".replace(",", ".") if vehicle.next_service_odometer else "mốc định kỳ (+5.000 km)"
    next_date_str = vehicle.next_service_date.strftime("%d/%m/%Y") if vehicle.next_service_date else "định kỳ 6 tháng"

    title = f"Nhắc lịch bảo dưỡng định kỳ xe {vehicle.plate_normalized}"
    msg = (
        f"Kính chào {vehicle.customer.full_name}, xe {vehicle.plate_normalized} ({vehicle.brand} {vehicle.model}) "
        f"có lịch bảo dưỡng định kỳ tiếp theo tại mốc {next_odo_str} hoặc ngày {next_date_str}. "
        f"Quý khách vui lòng đặt lịch hẹn để xe luôn vận hành an toàn và bền bỉ!"
    )

    if vehicle.customer and vehicle.customer.user:
        notify_user(
            recipient=vehicle.customer.user,
            title=title,
            message=msg,
            link=f"{reverse('appointments:appointment_book')}?vehicle_id={vehicle.pk}",
            icon="bi-calendar2-heart-fill",
            color="warning",
            send_email=True,
        )
    elif vehicle.customer and getattr(vehicle.customer, "user", None) is None:
        # Khách vãng lai chưa có tài khoản: vẫn ghi nhận gửi thông báo
        send_system_email(
            recipient_email=f"customer-{vehicle.customer.phone}@garamanager.vn",
            subject=title,
            message=msg,
        )

    return vehicle

