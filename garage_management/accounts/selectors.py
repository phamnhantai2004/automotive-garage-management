"""
accounts/selectors.py – Truy vấn chỉ đọc cho tài khoản.
"""

from .models import User


def get_active_technicians():
    """Trả về danh sách kỹ thuật viên đang hoạt động."""
    return User.objects.filter(role=User.ROLE_TECHNICIAN, is_active=True).order_by("full_name")


def get_all_technicians():
    """Trả về tất cả kỹ thuật viên (kể cả đã khóa)."""
    return User.objects.filter(role=User.ROLE_TECHNICIAN).order_by("-is_active", "full_name")


def get_technician_by_id(technician_id):
    """Trả về kỹ thuật viên theo ID."""
    try:
        return User.objects.get(pk=technician_id, role=User.ROLE_TECHNICIAN)
    except User.DoesNotExist:
        return None
