"""
customers/selectors.py – Truy vấn xe theo phạm vi người dùng.
"""

from .models import CustomerProfile, Vehicle


def get_vehicles_for_actor(actor):
    """Trả về xe trong phạm vi actor (customer: xe của mình; manager: tất cả)."""
    qs = Vehicle.objects.select_related("customer").order_by("-id")
    if actor.role == "manager":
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


def get_all_customers():
    """Trả về tất cả hồ sơ khách hàng (manager only)."""
    return CustomerProfile.objects.select_related("user").order_by("full_name")


def get_customer_profile_for_user(user):
    """Lấy CustomerProfile của một user (nếu có)."""
    try:
        return user.customer_profile
    except CustomerProfile.DoesNotExist:
        return None
