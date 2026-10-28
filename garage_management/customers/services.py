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

    if actor.role == "manager":
        return vehicle

    # Customer chỉ thao tác xe của mình
    if not hasattr(actor, "customer_profile") or vehicle.customer_id != actor.customer_profile.id:
        raise BusinessError("Bạn không có quyền thao tác xe này.", code="FORBIDDEN", status=403)

    return vehicle
