from django.contrib import admin

from .models import CustomerProfile, Vehicle


class VehicleInline(admin.TabularInline):
    model = Vehicle
    extra = 0
    fields = ("plate_normalized", "brand", "model", "manufacture_year", "is_active")
    readonly_fields = ("plate_normalized", "brand", "model", "manufacture_year", "is_active")
    can_delete = False


@admin.register(CustomerProfile)
class CustomerProfileAdmin(admin.ModelAdmin):
    """
    Quản lý hồ sơ khách hàng trong Django Admin:
    - Cả Quản lý (role='manager') và Admin (is_superuser=True) đều có quyền xem.
    - Chỉ Admin (is_superuser=True) mới có quyền thay đổi / thêm / xóa thông tin khách hàng.
    """

    list_display = ("id", "full_name", "phone", "user", "address", "is_active")
    list_filter = ("is_active",)
    search_fields = ("full_name", "phone", "address", "user__email")
    ordering = ("-id",)
    inlines = [VehicleInline]

    def has_module_permission(self, request):
        if not request.user.is_authenticated:
            return False
        return request.user.is_superuser or getattr(request.user, "role", None) == "manager"

    def has_view_permission(self, request, obj=None):
        if not request.user.is_authenticated:
            return False
        return request.user.is_superuser or getattr(request.user, "role", None) == "manager"

    def has_add_permission(self, request):
        return bool(request.user.is_authenticated and request.user.is_superuser)

    def has_change_permission(self, request, obj=None):
        return bool(request.user.is_authenticated and request.user.is_superuser)

    def has_delete_permission(self, request, obj=None):
        return bool(request.user.is_authenticated and request.user.is_superuser)


@admin.register(Vehicle)
class VehicleAdmin(admin.ModelAdmin):
    list_display = ("plate_normalized", "brand", "model", "manufacture_year", "customer", "is_active")
    list_filter = ("is_active", "brand", "manufacture_year")
    search_fields = ("plate_normalized", "brand", "model", "customer__full_name", "customer__phone")
    ordering = ("-id",)

    def has_module_permission(self, request):
        if not request.user.is_authenticated:
            return False
        return request.user.is_superuser or getattr(request.user, "role", None) == "manager"

    def has_view_permission(self, request, obj=None):
        if not request.user.is_authenticated:
            return False
        return request.user.is_superuser or getattr(request.user, "role", None) == "manager"
