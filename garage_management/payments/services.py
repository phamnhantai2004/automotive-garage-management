"""
payments/services.py – Business logic cho thanh toán và bàn giao.
Khóa: RepairOrder trước khi tính số dư; Payment bất biến.
"""

from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.utils import timezone

from audit.services import log_event
from garage_management.api_utils import BusinessError
from workshop.models import Handover, RepairOrder

from .models import Payment


def _calc_total_due(order):
    """Tổng phải thu = tổng ACCEPTED quotation lines (chỉ tính dòng khách đã duyệt)."""
    from django.db.models import F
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


def _calc_total_paid(order):
    """Tổng đã thu."""
    result = order.payments.aggregate(total=Sum("amount"))["total"]
    return result or Decimal(0)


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
