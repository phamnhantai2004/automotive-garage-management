"""
Permission helpers – kiểm tra quyền theo vai trò và đối tượng.
Không dùng Django permissions framework cho nghiệp vụ.
"""

from functools import wraps

from django.core.exceptions import PermissionDenied


def require_role(*roles):
    """Decorator: chỉ cho phép user có role trong danh sách."""
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if not request.user.is_authenticated:
                raise PermissionDenied("Chưa đăng nhập.")
            if request.user.role not in roles:
                raise PermissionDenied("Bạn không có quyền truy cập.")
            return view_func(request, *args, **kwargs)
        return _wrapped
    return decorator


def require_manager(view_func):
    """Decorator: cho phép manager hoặc admin (superuser)."""
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            raise PermissionDenied("Chưa đăng nhập.")
        if request.user.role != "manager" and not request.user.is_superuser:
            raise PermissionDenied("Bạn không có quyền truy cập.")
        return view_func(request, *args, **kwargs)
    return _wrapped


def require_admin(view_func):
    """Decorator: chỉ cho phép admin (is_superuser)."""
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            raise PermissionDenied("Chưa đăng nhập.")
        if not request.user.is_superuser:
            raise PermissionDenied("Chỉ Admin mới có quyền thực hiện thao tác này.")
        return view_func(request, *args, **kwargs)
    return _wrapped


def require_technician(view_func):
    """Decorator: chỉ cho phép technician."""
    return require_role("technician")(view_func)


def require_staff(view_func):
    """Decorator: cho phép cả manager và technician."""
    return require_role("manager", "technician")(view_func)


def require_customer(view_func):
    """Decorator: chỉ cho phép customer."""
    return require_role("customer")(view_func)


def require_authenticated(view_func):
    """Decorator: chỉ cho phép user đã đăng nhập."""
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            raise PermissionDenied("Chưa đăng nhập.")
        return view_func(request, *args, **kwargs)
    return _wrapped


def check_object_owner(user, obj, owner_field="customer"):
    """
    Kiểm tra user là chủ sở hữu đối tượng.
    Dùng cho customer xem xe/lịch/phiếu của mình.
    """
    if user.role == "manager":
        return True  # Manager xem được tất cả
    owner = getattr(obj, owner_field, None)
    if owner is None:
        return False
    # So sánh với customer_profile của user
    if hasattr(user, "customer_profile"):
        return owner.id == user.customer_profile.id
    return False


def check_vehicle_owner(user, vehicle):
    """Kiểm tra user là chủ xe."""
    return check_object_owner(user, vehicle, "customer")
