from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.core.validators import RegexValidator
from django.db import models


class UserManager(BaseUserManager):
    """Custom manager: email-based authentication, no username."""

    use_in_migrations = True

    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("Email is required")
        email = self.normalize_email(email.strip()).lower()
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.full_clean()
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("role", "manager")
        if not extra_fields.get("is_staff"):
            raise ValueError("Superuser must have is_staff=True.")
        if not extra_fields.get("is_superuser"):
            raise ValueError("Superuser must have is_superuser=True.")
        return self.create_user(email, password, **extra_fields)


class User(AbstractUser):
    """
    Custom User: login by email, role-based access.
    Roles: customer, technician, manager.
    """

    ROLE_CUSTOMER = "customer"
    ROLE_TECHNICIAN = "technician"
    ROLE_MANAGER = "manager"
    ROLE_CHOICES = [
        (ROLE_CUSTOMER, "Khách hàng"),
        (ROLE_TECHNICIAN, "Kỹ thuật viên"),
        (ROLE_MANAGER, "Quản lý"),
    ]

    username = None  # Remove username, use email instead
    email = models.EmailField("Email", max_length=254, unique=True)
    full_name = models.CharField("Họ và tên", max_length=100)
    phone = models.CharField(
        "Điện thoại",
        max_length=16,
        validators=[
            RegexValidator(
                r"^\+?[0-9]{10,15}$",
                "Số điện thoại phải gồm 10-15 chữ số, có thể bắt đầu bằng dấu +.",
            )
        ],
    )
    role = models.CharField(
        "Vai trò",
        max_length=16,
        choices=ROLE_CHOICES,
        default=ROLE_CUSTOMER,
    )
    must_change_password = models.BooleanField(
        "Phải đổi mật khẩu",
        default=False,
        help_text="True khi tài khoản kỹ thuật viên mới được tạo.",
    )

    objects = UserManager()
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name", "phone"]

    class Meta:
        db_table = "user"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    role__in=["customer", "technician", "manager"]
                ),
                name="ck_user_role",
            ),
        ]
        indexes = [
            models.Index(
                fields=["role", "is_active"], name="ix_user_role_active"
            ),
        ]
        verbose_name = "Tài khoản"
        verbose_name_plural = "Tài khoản"

    def __str__(self):
        return f"{self.full_name} ({self.email})"

    def has_role(self, role):
        """Check if user is active and has the specified role."""
        return self.is_active and self.role == role

    @property
    def is_customer(self):
        return self.role == self.ROLE_CUSTOMER

    @property
    def is_technician(self):
        return self.role == self.ROLE_TECHNICIAN

    @property
    def is_manager(self):
        return self.role == self.ROLE_MANAGER

    @property
    def is_admin(self):
        """Admin hệ thống (superuser)."""
        return self.is_active and self.is_superuser

    @property
    def can_manage_customers(self):
        """Cả Quản lý (manager) và Admin (superuser) đều được xem/quản lý thông tin khách hàng."""
        return self.is_active and (self.role == self.ROLE_MANAGER or self.is_superuser)

    @property
    def can_edit_customer(self):
        """Chỉ Admin (superuser) mới có quyền thay đổi thông tin khách hàng."""
        return self.is_active and self.is_superuser
