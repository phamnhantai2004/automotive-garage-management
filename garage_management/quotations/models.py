import uuid

from django.conf import settings
from django.db import models

from catalog.models import CatalogItem


class Quotation(models.Model):
    """Một phiên bản báo giá gốc hoặc đề nghị bổ sung."""

    KIND_BASE = "BASE"
    KIND_SUPPLEMENT = "SUPPLEMENT"
    KIND_CHOICES = [
        (KIND_BASE, "Báo giá gốc"),
        (KIND_SUPPLEMENT, "Bổ sung"),
    ]

    STATUS_DRAFT = "DRAFT"
    STATUS_PENDING = "PENDING"
    STATUS_ACCEPTED = "ACCEPTED"
    STATUS_REJECTED = "REJECTED"
    STATUS_SUPERSEDED = "SUPERSEDED"
    STATUS_CHOICES = [
        (STATUS_DRAFT, "Nháp"),
        (STATUS_PENDING, "Chờ duyệt"),
        (STATUS_ACCEPTED, "Đã duyệt"),
        (STATUS_REJECTED, "Từ chối"),
        (STATUS_SUPERSEDED, "Đã thay thế"),
    ]

    CHANNEL_PORTAL = "PORTAL"
    CHANNEL_DIRECT = "DIRECT"
    CHANNEL_CHOICES = [
        (CHANNEL_PORTAL, "Qua hệ thống"),
        (CHANNEL_DIRECT, "Trực tiếp"),
    ]

    order = models.ForeignKey(
        "workshop.RepairOrder", on_delete=models.PROTECT,
        related_name="quotations", verbose_name="Phiếu sửa chữa",
    )
    series_id = models.UUIDField("Nhóm phiên bản", default=uuid.uuid4)
    revision = models.PositiveIntegerField("Phiên bản", default=1)
    kind = models.CharField(
        "Loại", max_length=16,
        choices=KIND_CHOICES, default=KIND_BASE,
    )
    status = models.CharField(
        "Trạng thái", max_length=32,
        choices=STATUS_CHOICES, default=STATUS_DRAFT,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="created_quotations", verbose_name="Người lập",
    )
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        null=True, blank=True,
        related_name="decided_quotations", verbose_name="Người quyết định",
    )
    decision_channel = models.CharField(
        "Kênh quyết định", max_length=16,
        choices=CHANNEL_CHOICES, null=True, blank=True,
    )
    confirmed_person = models.TextField(
        "Người xác nhận thực tế", default="", blank=True,
    )
    decision_note = models.TextField(
        "Ghi chú quyết định", default="", blank=True,
    )
    created_at = models.DateTimeField("Ngày tạo", auto_now_add=True)
    sent_at = models.DateTimeField("Ngày gửi", null=True, blank=True)
    decided_at = models.DateTimeField("Ngày quyết định", null=True, blank=True)

    class Meta:
        db_table = "quotation"
        constraints = [
            models.UniqueConstraint(
                fields=["series_id", "revision"],
                name="uq_quote_series_revision",
            ),
        ]
        indexes = [
            models.Index(
                fields=["order", "kind", "status"],
                name="ix_quote_order_kind_status",
            ),
        ]
        verbose_name = "Báo giá"
        verbose_name_plural = "Báo giá"

    def __str__(self):
        return f"Quote #{self.pk} [{self.kind} v{self.revision}] - {self.status}"

    @property
    def total(self):
        """Tổng tiền báo giá (nếu đã duyệt chỉ tính các dòng được khách chấp thuận)."""
        from django.db.models import F, Sum
        lines_qs = self.lines.filter(is_accepted=True) if self.status == self.STATUS_ACCEPTED else self.lines.all()
        result = lines_qs.aggregate(
            total=Sum(F("quantity") * F("unit_price"))
        )
        return result["total"] or 0

    @property
    def raw_total(self):
        """Tổng tiền toàn bộ các dòng ban đầu."""
        from django.db.models import F, Sum
        result = self.lines.aggregate(
            total=Sum(F("quantity") * F("unit_price"))
        )
        return result["total"] or 0


class QuotationLine(models.Model):
    """Chi tiết giá lưu độc lập với biến động danh mục."""

    quotation = models.ForeignKey(
        Quotation, on_delete=models.PROTECT,
        related_name="lines", verbose_name="Báo giá",
    )
    catalog_item = models.ForeignKey(
        CatalogItem, on_delete=models.PROTECT,
        related_name="quotation_lines", verbose_name="Danh mục",
    )
    # Snapshot fields
    code_snapshot = models.CharField("Mã (snapshot)", max_length=30)
    name_snapshot = models.CharField("Tên (snapshot)", max_length=150)
    kind_snapshot = models.CharField("Loại (snapshot)", max_length=16)
    unit_snapshot = models.CharField("Đơn vị (snapshot)", max_length=30)
    quantity = models.PositiveIntegerField("Số lượng", default=1)
    unit_price = models.DecimalField(
        "Đơn giá (VND)", max_digits=18, decimal_places=0,
    )
    is_mandatory = models.BooleanField(
        "Hạng mục bắt buộc",
        default=False,
        help_text="Nếu True, khách hàng bắt buộc phải thực hiện khi duyệt báo giá (không được bỏ tích lẻ).",
    )
    is_accepted = models.BooleanField("Khách chấp thuận", default=True)

    class Meta:
        db_table = "quotation_line"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0),
                name="ck_qline_qty_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(unit_price__gte=0),
                name="ck_qline_price_nonneg",
            ),
        ]
        verbose_name = "Dòng báo giá"
        verbose_name_plural = "Dòng báo giá"

    def __str__(self):
        return f"{self.name_snapshot} x{self.quantity}"

    @property
    def line_total(self):
        return self.quantity * self.unit_price
