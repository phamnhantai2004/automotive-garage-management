"""
customers/selectors.py – Truy vấn xe và hồ sơ khách hàng theo phạm vi người dùng.
"""

from django.db.models import Count, Q

from .models import CustomerProfile, Vehicle


def get_vehicles_for_actor(actor):
    """Trả về xe trong phạm vi actor (customer: xe của mình; manager/admin: tất cả)."""
    qs = Vehicle.objects.select_related("customer").order_by("-id")
    if actor.role == "manager" or getattr(actor, "is_superuser", False):
        return qs
    if hasattr(actor, "customer_profile"):
        return qs.filter(customer=actor.customer_profile)
    return qs.none()


def get_vehicle_by_id_for_actor(actor, vehicle_id):
    """Lấy xe theo ID trong phạm vi actor."""
    try:
        vehicle = get_vehicles_for_actor(actor).get(pk=vehicle_id)
        return vehicle
    except Vehicle.DoesNotExist:
        return None


def get_all_customers(*, q="", status="", customer_type=""):
    """
    Trả về danh sách hồ sơ khách hàng phục vụ Quản lý & Admin.
    Hỗ trợ tìm kiếm theo tên, SĐT, email, biển số xe và lọc theo trạng thái / loại khách.
    """
    qs = (
        CustomerProfile.objects
        .select_related("user")
        .prefetch_related("vehicles")
        .annotate(
            vehicle_count=Count("vehicles", distinct=True),
            order_count=Count("repair_orders", distinct=True),
        )
        .order_by("-id")
    )

    if q:
        q = q.strip()
        qs = qs.filter(
            Q(full_name__icontains=q)
            | Q(phone__icontains=q)
            | Q(address__icontains=q)
            | Q(user__email__icontains=q)
            | Q(vehicles__plate_normalized__icontains=q.replace("-", "").replace(".", "").replace(" ", ""))
        ).distinct()

    if status == "active":
        qs = qs.filter(is_active=True)
    elif status == "inactive":
        qs = qs.filter(is_active=False)

    if customer_type == "registered":
        qs = qs.filter(user__isnull=False)
    elif customer_type == "walkin":
        qs = qs.filter(user__isnull=True)

    return qs


def get_customer_by_id_for_actor(actor, customer_id):
    """
    Lấy hồ sơ khách hàng theo ID cho Quản lý hoặc Admin.
    """
    if actor.role != "manager" and not getattr(actor, "is_superuser", False):
        return None
    try:
        return (
            CustomerProfile.objects
            .select_related("user")
            .prefetch_related("vehicles")
            .get(pk=customer_id)
        )
    except CustomerProfile.DoesNotExist:
        return None


def get_customer_profile_for_user(user):
    """Lấy CustomerProfile của một user (nếu có)."""
    try:
        return user.customer_profile
    except CustomerProfile.DoesNotExist:
        return None
