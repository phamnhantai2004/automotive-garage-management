import hashlib

from django.conf import settings
from django.db import models


class Payment(models.Model):
    """Một khoản tiền thực nhận do quản lý xác nhận."""

    METHOD_CASH = "CASH"
    METHOD_TRANSFER = "TRANSFER"
    METHOD_CHOICES = [
        (METHOD_CASH, "Tiền mặt"),
        (METHOD_TRANSFER, "Chuyển khoản"),
    ]

    TYPE_SETTLEMENT = "SETTLEMENT"
    TYPE_DEPOSIT = "DEPOSIT"
    TYPE_CHOICES = [
        (TYPE_SETTLEMENT, "Thanh toán phiếu"),
        (TYPE_DEPOSIT, "Đặt cọc trước (30%)"),
    ]

    STATUS_PENDING = "PENDING"
    STATUS_CONFIRMED = "CONFIRMED"
    STATUS_REJECTED = "REJECTED"
    STATUS_REFUNDED = "REFUNDED"
    STATUS_CHOICES = [
        (STATUS_PENDING, "Chờ quản lý xác nhận"),
        (STATUS_CONFIRMED, "Đã xác nhận"),
        (STATUS_REJECTED, "Từ chối"),
        (STATUS_REFUNDED, "Đã hoàn cọc"),
    ]

    order = models.ForeignKey(
        "workshop.RepairOrder", on_delete=models.PROTECT,
        related_name="payments", verbose_name="Phiếu sửa chữa",
    )
    amount = models.DecimalField(
        "Số tiền (VND)", max_digits=18, decimal_places=0,
    )
    method = models.CharField(
        "Phương thức", max_length=16, choices=METHOD_CHOICES,
    )
    payment_type = models.CharField(
        "Loại khoản thu", max_length=16, choices=TYPE_CHOICES, default=TYPE_SETTLEMENT,
    )
    status = models.CharField(
        "Trạng thái", max_length=16, choices=STATUS_CHOICES, default=STATUS_CONFIRMED,
    )
    note = models.CharField(
        "Ghi chú / Nội dung chuyển khoản", max_length=255, blank=True, default="",
    )
    request_key = models.CharField(
        "Khóa chống lặp", max_length=32, unique=True,
    )
    payload_fingerprint = models.CharField(
        "Fingerprint", max_length=64,
    )
    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="received_payments", verbose_name="Người thực hiện",
    )
    confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        null=True, blank=True,
        related_name="confirmed_payments", verbose_name="Người xác nhận",
    )
    confirmed_at = models.DateTimeField("Thời điểm xác nhận", null=True, blank=True)
    paid_at = models.DateTimeField("Thời điểm thu", auto_now_add=True)

    class Meta:
        db_table = "payment"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name="ck_payment_amount_positive",
            ),
        ]
        indexes = [
            models.Index(
                fields=["order", "paid_at"],
                name="ix_payment_order_paid",
            ),
            models.Index(
                fields=["paid_at"],
                name="ix_payment_paid",
            ),
        ]
        verbose_name = "Khoản thu"
        verbose_name_plural = "Khoản thu"

    def __str__(self):
        return f"Payment #{self.pk} - {self.amount:,.0f} VND"

    @staticmethod
    def compute_fingerprint(order_id, amount, method):
        """SHA-256 hex digest of canonical payment content."""
        canonical = f"{order_id}|{amount}|{method}"
        return hashlib.sha256(canonical.encode()).hexdigest()
