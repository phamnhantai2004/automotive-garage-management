"""
payments/services.py – Business logic cho thanh toán và bàn giao.
Khóa: RepairOrder trước khi tính số dư; Payment bất biến.
"""

from decimal import Decimal
import uuid

from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.urls import reverse
from django.utils import timezone

from audit.services import log_event
from core.services import notify_managers, notify_user
from garage_management.api_utils import BusinessError
from workshop.models import Handover, RepairOrder

from .models import Payment


def _calc_total_due(order):
    """Tổng phải thu = tổng ACCEPTED quotation lines (chỉ tính dòng khách đã duyệt)."""
    from quotations.models import Quotation
    result = (
        order.quotations
        .filter(status=Quotation.STATUS_ACCEPTED)
        .filter(lines__is_accepted=True)
        .values_list("lines__quantity", "lines__unit_price")
    )
    total = Decimal(0)
    for qty, price in result:
        if qty and price:
            total += qty * price
    return total


def _calc_invoice_total(order):
    """
    Tổng tiền hóa đơn làm cơ sở tính cọc trước (30%):
    - Ưu tiên tổng các báo giá đã duyệt (_calc_total_due).
    - Nếu chưa duyệt nhưng đã có báo giá gửi khách (PENDING), lấy tổng báo giá PENDING.
    """
    accepted_total = _calc_total_due(order)
    if accepted_total > 0:
        return accepted_total

    from quotations.models import Quotation
    pending_lines = (
        order.quotations
        .filter(status=Quotation.STATUS_PENDING)
        .values_list("lines__quantity", "lines__unit_price")
    )
    pending_total = Decimal(0)
    for qty, price in pending_lines:
        if qty and price:
            pending_total += qty * price
    return pending_total


def calc_suggested_deposit(invoice_total, percent=30):
    """Tính số tiền cọc trước đề xuất (mặc định 30% tổng hóa đơn)."""
    if not invoice_total or invoice_total <= 0:
        return Decimal(0)
    raw = (Decimal(str(invoice_total)) * Decimal(str(percent))) / Decimal("100")
    return raw.quantize(Decimal("1"))


def _calc_total_paid(order):
    """Tổng đã thu (bao gồm cả tiền đặt cọc trước và thanh toán)."""
    result = order.payments.aggregate(total=Sum("amount"))["total"]
    return result or Decimal(0)


@transaction.atomic
def record_customer_deposit(*, actor, order, amount=None, request_key=None, note=""):
    """
    Khách hàng đặt cọc trước (~30% tổng hóa đơn) bằng phương thức Chuyển khoản
    và gửi thông báo về cho Quản lý.
    """
    is_owner_customer = (
        actor.role == "customer"
        and hasattr(actor, "customer_profile")
        and order.customer_id == actor.customer_profile.id
    )
    is_manager_or_admin = (actor.role == "manager" or getattr(actor, "is_superuser", False))

    if not (is_owner_customer or is_manager_or_admin):
        raise BusinessError(
            "Bạn không có quyền thực hiện đặt cọc cho phiếu sửa chữa này.",
            code="FORBIDDEN",
            status=403,
        )

    if not request_key:
        request_key = uuid.uuid4().hex

    existing = Payment.objects.filter(request_key=request_key).first()
    if existing:
        if existing.order_id == order.pk:
            return existing
        raise BusinessError(
            "Khóa giao dịch đã được dùng cho phiếu khác.",
            code="KEY_CONFLICT",
            status=409,
        )

    # Khóa order trước khi kiểm tra số dư
    order = RepairOrder.objects.select_for_update().select_related("customer", "vehicle").get(pk=order.pk)

    if order.status in (RepairOrder.STATUS_CANCELLED, RepairOrder.STATUS_DELIVERED):
        raise BusinessError(
            "Không thể đặt cọc cho phiếu đã hủy hoặc đã bàn giao xe.",
            code="INVALID_STATUS",
        )

    invoice_total = _calc_invoice_total(order)
    if invoice_total <= 0:
        raise BusinessError(
            "Phiếu sửa chữa chưa có báo giá / hóa đơn để tính số tiền đặt cọc.",
            code="NO_INVOICE_AMOUNT",
        )

    total_paid = _calc_total_paid(order)
    remaining = invoice_total - total_paid
    if remaining <= 0:
        raise BusinessError(
            "Phiếu sửa chữa này đã được thanh toán đủ, không cần đặt cọc thêm.",
            code="ALREADY_PAID",
        )

    suggested_30 = calc_suggested_deposit(invoice_total, 30)
    if amount is None or str(amount).strip() == "":
        amount = min(suggested_30, remaining)
    else:
        amount = Decimal(str(amount))

    if amount <= 0:
        raise BusinessError("Số tiền đặt cọc phải lớn hơn 0.", code="INVALID_AMOUNT")

    if amount > remaining:
        raise BusinessError(
            f"Số tiền đặt cọc vượt quá số tiền còn lại ({remaining:,.0f} VND).",
            code="AMOUNT_EXCEEDS_REMAINING",
        )

    method = Payment.METHOD_TRANSFER
    clean_note = (note or "").strip()
    if not clean_note:
        clean_note = f"Khách chuyển khoản cọc trước (~30%) phiếu {order.code} - Xe {order.vehicle.plate_normalized}"

    fingerprint = Payment.compute_fingerprint(order.pk, amount, method)

    try:
        payment = Payment.objects.create(
            order=order,
            amount=amount,
            method=method,
            payment_type=Payment.TYPE_DEPOSIT,
            note=clean_note,
            request_key=request_key,
            payload_fingerprint=fingerprint,
            received_by=actor,
        )
    except IntegrityError:
        existing = Payment.objects.get(request_key=request_key)
        if existing.order_id == order.pk:
            return existing
        raise BusinessError("Xung đột giao dịch đặt cọc.", code="PAYMENT_CONFLICT", status=409)

    log_event(
        actor=actor,
        action="DEPOSIT_RECORDED",
        order=order,
        details={
            "amount": str(amount),
            "method": method,
            "payment_type": Payment.TYPE_DEPOSIT,
            "payment_id": payment.pk,
            "note": clean_note,
        },
    )

    # Tính tỷ lệ % thực tế để hiển thị trong thông báo cho quản lý
    pct = round((amount / invoice_total) * Decimal("100"))
    notify_managers(
        title=f"Khách đã cọc trước {amount:,.0f} ₫ ({pct}%) – Phiếu {order.code}",
        message=(
            f"Khách hàng {order.customer.full_name} (xe {order.vehicle.plate_normalized}) "
            f"vừa chuyển khoản đặt cọc {amount:,.0f} ₫ (~{pct}% tổng hóa đơn {invoice_total:,.0f} ₫). "
            f"Nội dung: {clean_note}"
        ),
        link=reverse("workshop:order_detail", args=[order.pk]),
        icon="bi-cash-coin",
        color="success",
    )

    return payment


@transaction.atomic
def record_payment(*, actor, order, amount, method, request_key):
    """
    US-19: Ghi nhận khoản thu.
    - Khóa order trước khi tính số dư.
    - Chống lặp bằng request_key (UNIQUE).
    - Payment bất biến; không vượt số còn thiếu.
    """
    if actor.role != "manager":
        raise BusinessError("Chỉ quản lý ghi nhận thanh toán.", code="FORBIDDEN", status=403)

    amount = Decimal(str(amount))
    if amount <= 0:
        raise BusinessError("Số tiền phải lớn hơn 0.", code="INVALID_AMOUNT")

    # Kiểm tra request_key đã tồn tại (idempotency)
    existing = Payment.objects.filter(request_key=request_key).first()
    if existing:
        # Retry: trả kết quả cũ nếu cùng phiếu
        if existing.order_id == order.pk:
            return existing
        raise BusinessError(
            "Khóa thanh toán đã được dùng cho phiếu khác.",
            code="KEY_CONFLICT",
            status=409,
        )

    # Khóa order
    order = RepairOrder.objects.select_for_update().get(pk=order.pk)

    if order.status != RepairOrder.STATUS_READY:
        raise BusinessError("Phiếu phải ở trạng thái Sẵn sàng để thu tiền.", code="INVALID_STATUS")

    total_due = _calc_total_due(order)
    total_paid = _calc_total_paid(order)
    remaining = total_due - total_paid

    if amount > remaining:
        raise BusinessError(
            f"Số tiền vượt quá còn thiếu ({remaining:,.0f} VND).",
            code="AMOUNT_EXCEEDS_REMAINING",
        )

    fingerprint = Payment.compute_fingerprint(order.pk, amount, method)

    try:
        payment = Payment.objects.create(
            order=order,
            amount=amount,
            method=method,
            request_key=request_key,
            payload_fingerprint=fingerprint,
            received_by=actor,
        )
    except IntegrityError:
        # Race condition trên request_key
        existing = Payment.objects.get(request_key=request_key)
        if existing.order_id == order.pk:
            return existing
        raise BusinessError("Xung đột thanh toán.", code="PAYMENT_CONFLICT", status=409)

    log_event(
        actor=actor,
        action="PAYMENT_RECORDED",
        order=order,
        details={"amount": str(amount), "method": method, "payment_id": payment.pk},
    )

    return payment


@transaction.atomic
def handover_vehicle(*, actor, order, recipient_name, notes=""):
    """
    US-20: Bàn giao xe.
    - Yêu cầu READY, nợ 0, kiểm tra PASS.
    - Tạo Handover duy nhất.
    """
    if actor.role != "manager":
        raise BusinessError("Chỉ quản lý bàn giao xe.", code="FORBIDDEN", status=403)

    # Khóa order
    order = RepairOrder.objects.select_for_update().get(pk=order.pk)

    if order.status != RepairOrder.STATUS_READY:
        raise BusinessError("Phiếu phải ở trạng thái Sẵn sàng để bàn giao.", code="INVALID_STATUS")

    # Kiểm tra nợ
    total_due = _calc_total_due(order)
    total_paid = _calc_total_paid(order)
    if total_paid < total_due:
        raise BusinessError(
            f"Còn nợ {total_due - total_paid:,.0f} VND. Chưa thể bàn giao.",
            code="OUTSTANDING_BALANCE",
        )

    # Kiểm tra Handover đã tồn tại
    if Handover.objects.filter(order=order).exists():
        raise BusinessError("Xe đã được bàn giao.", code="ALREADY_DELIVERED")

    handover = Handover.objects.create(
        order=order,
        delivered_by=actor,
        recipient_name=recipient_name,
        notes=notes,
    )

    order.status = RepairOrder.STATUS_DELIVERED
    order.save(update_fields=["status", "updated_at"])

    log_event(
        actor=actor,
        action="VEHICLE_DELIVERED",
        order=order,
        after_state=RepairOrder.STATUS_DELIVERED,
        details={"recipient": recipient_name},
    )

    return handover
