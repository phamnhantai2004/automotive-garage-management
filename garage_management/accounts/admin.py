from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    """Admin config for custom User model (email-based login)."""

    list_display = ("email", "full_name", "phone", "role", "is_active", "date_joined")
    list_filter = ("role", "is_active", "must_change_password")
    search_fields = ("email", "full_name", "phone")
    ordering = ("-date_joined",)

    # Override fieldsets for email-based user (no username)
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        (
            "Thông tin cá nhân",
            {"fields": ("full_name", "phone")},
        ),
        (
            "Vai trò & Quyền",
            {
                "fields": (
                    "role",
                    "is_active",
                    "must_change_password",
                    "is_staff",
                    "is_superuser",
                    "groups",
                    "user_permissions",
                ),
            },
        ),
        (
            "Ngày quan trọng",
            {"fields": ("last_login", "date_joined")},
        ),
    )

    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "email",
                    "full_name",
                    "phone",
                    "role",
                    "password1",
                    "password2",
                ),
            },
        ),
    )
