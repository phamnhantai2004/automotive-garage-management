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
    low_stock_threshold = models.PositiveIntegerField(
        "Ngưỡng tồn kho thấp",
        default=0,
        help_text="Chỉ dùng khi bật tính năng kho (US-25).",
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

    def snapshot(self):
        """Return dict for quotation line snapshot."""
        return {
            "code_snapshot": self.code,
            "name_snapshot": self.name,
            "kind_snapshot": self.kind,
            "unit_snapshot": self.unit,
            "is_mandatory": self.is_mandatory,
        }
