from django.conf import settings
from django.db import models


class CatalogItem(models.Model):
    """Danh mục chung cho dịch vụ và phụ tùng."""

    KIND_SERVICE = "SERVICE"
    KIND_PART = "PART"
    KIND_CHOICES = [
        (KIND_SERVICE, "Dịch vụ"),
        (KIND_PART, "Phụ tùng"),
    ]

    code = models.CharField("Mã", max_length=30, unique=True)
    kind = models.CharField("Loại", max_length=16, choices=KIND_CHOICES)
    name = models.CharField("Tên", max_length=150)
    unit = models.CharField("Đơn vị tính", max_length=30)
    reference_price = models.DecimalField(
        "Giá tham khảo (VND)",
        max_digits=18,
        decimal_places=0,
        default=0,
        help_text="Giá VND không âm, dùng làm mặc định khi lập báo giá.",
    )
    is_active = models.BooleanField("Đang sử dụng", default=True)
    is_mandatory = models.BooleanField(
        "Bắt buộc thực hiện",
        default=False,
        help_text="True: Hạng mục bắt buộc (an toàn/cốt lõi); False: Hạng mục tùy chọn (khách có thể bỏ chọn khi duyệt báo giá).",
    )
    stock_quantity = models.PositiveIntegerField(
        "Số lượng tồn kho",
        default=20,
        help_text="Số lượng tồn kho hiện tại trong kho phụ tùng (áp dụng cho PART).",
    )
    low_stock_threshold = models.PositiveIntegerField(
        "Ngưỡng cảnh báo tồn thấp",
        default=5,
        help_text="Cảnh báo khi số lượng tồn kho <= ngưỡng này (US-25).",
    )

    class Meta:
        db_table = "catalog_item"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(kind__in=["SERVICE", "PART"]),
                name="ck_catalog_kind",
            ),
            models.CheckConstraint(
                condition=models.Q(reference_price__gte=0),
                name="ck_catalog_price_nonneg",
            ),
        ]
        indexes = [
            models.Index(
                fields=["kind", "is_active"], name="ix_catalog_kind_active"
            ),
        ]
        verbose_name = "Danh mục"
        verbose_name_plural = "Danh mục"

    def __str__(self):
        return f"[{self.code}] {self.name}"

    @property
    def is_low_stock(self):
        """True nếu là Phụ tùng đang dùng và tồn kho <= ngưỡng cảnh báo."""
        return (
            self.kind == self.KIND_PART
            and self.is_active
            and self.stock_quantity <= self.low_stock_threshold
        )

    @property
    def is_out_of_stock(self):
        """True nếu là Phụ tùng đang dùng và tồn kho = 0."""
        return self.kind == self.KIND_PART and self.is_active and self.stock_quantity == 0

    def snapshot(self):
        """Return dict for quotation line snapshot."""
        return {
            "code_snapshot": self.code,
            "name_snapshot": self.name,
            "kind_snapshot": self.kind,
            "unit_snapshot": self.unit,
            "is_mandatory": self.is_mandatory,
        }


class StockMovement(models.Model):
    """Lịch sử nhập / xuất / điều chỉnh tồn kho phụ tùng."""

    MOVE_IN = "IN"
    MOVE_OUT = "OUT"
    MOVE_ADJUST = "ADJUST"
    MOVE_CHOICES = [
        (MOVE_IN, "Nhập kho"),
        (MOVE_OUT, "Xuất kho sửa chữa"),
        (MOVE_ADJUST, "Kiểm kê / Điều chỉnh"),
    ]

    item = models.ForeignKey(
        CatalogItem,
        on_delete=models.CASCADE,
        related_name="stock_movements",
        verbose_name="Phụ tùng",
    )
    movement_type = models.CharField("Loại giao dịch", max_length=16, choices=MOVE_CHOICES)
    quantity = models.IntegerField("Số lượng thay đổi")
    stock_after = models.PositiveIntegerField("Tồn kho sau giao dịch")
    order = models.ForeignKey(
        "workshop.RepairOrder",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="stock_movements",
        verbose_name="Phiếu sửa chữa liên quan",
    )
    note = models.CharField("Ghi chú", max_length=255, blank=True, default="")
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="stock_movements",
        verbose_name="Người thực hiện",
    )
    created_at = models.DateTimeField("Thời điểm", auto_now_add=True)

    class Meta:
        db_table = "catalog_stock_movement"
        ordering = ["-created_at", "-id"]
        verbose_name = "Biến động kho phụ tùng"
        verbose_name_plural = "Biến động kho phụ tùng"

    def __str__(self):
        return f"{self.get_movement_type_display()} [{self.item.code}] ({self.quantity:+d}) -> Tồn: {self.stock_after}"

