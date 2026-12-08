from django.conf import settings
from django.db import models


class CustomerProfile(models.Model):
    """
    Hồ sơ khách hàng - độc lập tài khoản để hỗ trợ khách đến trực tiếp.
    user_id nullable: khách vãng lai chưa có tài khoản.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="customer_profile",
        verbose_name="Tài khoản",
    )
    full_name = models.CharField("Họ và tên", max_length=100)
    phone = models.CharField("Điện thoại", max_length=16)
    address = models.TextField("Địa chỉ", default="", blank=True)
    is_active = models.BooleanField("Đang hoạt động", default=True)

    class Meta:
        db_table = "customer_profile"
        indexes = [
            models.Index(fields=["phone"], name="ix_customer_phone"),
        ]
        verbose_name = "Hồ sơ khách hàng"
        verbose_name_plural = "Hồ sơ khách hàng"

    def __str__(self):
        return f"{self.full_name} ({self.phone})"

    def display_name(self):
        return self.full_name


class Vehicle(models.Model):
    """Phương tiện và chủ sở hữu hiện tại."""

    customer = models.ForeignKey(
        CustomerProfile,
        on_delete=models.PROTECT,
        related_name="vehicles",
        verbose_name="Chủ xe",
    )
    plate_normalized = models.CharField(
        "Biển số (chuẩn hóa)",
        max_length=20,
        unique=True,
        help_text="Bỏ dấu cách/gạch, viết hoa. VD: 43A12345",
    )
    brand = models.CharField("Hãng xe", max_length=100)
    model = models.CharField("Dòng xe", max_length=100)
    manufacture_year = models.PositiveSmallIntegerField("Năm sản xuất")
    is_active = models.BooleanField("Đang hoạt động", default=True)
    last_service_odometer = models.PositiveIntegerField(
        "Số km bảo dưỡng gần nhất", default=0,
    )
    next_service_odometer = models.PositiveIntegerField(
        "Mốc km bảo dưỡng định kỳ tiếp theo", default=0,
    )
    next_service_date = models.DateField(
        "Ngày hẹn bảo dưỡng định kỳ tiếp theo", null=True, blank=True,
    )

    class Meta:
        db_table = "vehicle"
        verbose_name = "Xe"
        verbose_name_plural = "Xe"

    def __str__(self):
        return f"{self.plate_normalized} - {self.brand} {self.model}"

    @staticmethod
    def normalize_plate(raw_plate: str) -> str:
        """Remove separators, uppercase."""
        return "".join(raw_plate.split()).replace("-", "").replace(".", "").upper()

    @property
    def active_repair_order(self):
        """Trả về phiếu sửa chữa đang mở tại gara (nếu xe đang ở xưởng)."""
        return (
            self.repair_orders
            .exclude(status__in=["DELIVERED", "CANCELLED"])
            .order_by("-received_at")
            .first()
        )

    @property
    def is_in_workshop(self):
        """True nếu xe hiện đang sửa chữa/tiếp nhận tại gara (chưa bàn giao hoặc hủy)."""
        return self.active_repair_order is not None

    @property
    def is_maintenance_due(self):
        """True nếu xe đã đến hoặc sắp đến (trong vòng 14 ngày) kỳ bảo dưỡng định kỳ."""
        from datetime import timedelta
        from django.utils import timezone
        if not self.next_service_date:
            return False
        today = timezone.now().date()
        return self.next_service_date <= today + timedelta(days=14)

