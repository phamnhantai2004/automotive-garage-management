"""
payments/services.py – Business logic cho thanh toán, đặt cọc, xác nhận/hoàn cọc và bàn giao.
Khóa: RepairOrder trước khi tính số dư; chỉ tính khoản thu CONFIRMED vào doanh thu & công nợ.
"""

from datetime import timedelta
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
    """Tổng đã thu thực tế (chỉ tính các khoản thu đã được CONFIRMED)."""
    result = (
        order.payments
        .filter(status=Payment.STATUS_CONFIRMED)
        .aggregate(total=Sum("amount"))["total"]
    )
    return result or Decimal(0)


def _calc_pending_deposit(order):
    """Tổng tiền cọc đang chờ quản lý đối soát / xác nhận (PENDING)."""
    result = (
        order.payments
        .filter(status=Payment.STATUS_PENDING, payment_type=Payment.TYPE_DEPOSIT)
        .aggregate(total=Sum("amount"))["total"]
    )
    return result or Decimal(0)


@transaction.atomic
def record_customer_deposit(*, actor, order, amount=None, request_key=None, note="", auto_confirm=False):
    """
    Khách hàng đặt cọc trước (~30% tổng hóa đơn) bằng phương thức Chuyển khoản:
    - Nếu do khách hàng gửi: tạo ở trạng thái PENDING (Chờ quản lý xác nhận) và gửi thông báo cho Quản lý.
    - Nếu do quản lý ghi nhận trực tiếp hoặc auto_confirm=True: tạo ở trạng thái CONFIRMED.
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
    pending_deposit = _calc_pending_deposit(order)
    remaining = invoice_total - total_paid - pending_deposit
    if remaining <= 0:
        raise BusinessError(
            "Phiếu sửa chữa này đã được thanh toán đủ hoặc đang có khoản cọc chờ xác nhận.",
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

    is_confirmed_immediately = is_manager_or_admin or auto_confirm
    initial_status = Payment.STATUS_CONFIRMED if is_confirmed_immediately else Payment.STATUS_PENDING
    confirmed_by = actor if is_confirmed_immediately else None
    confirmed_at = timezone.now() if is_confirmed_immediately else None

    fingerprint = Payment.compute_fingerprint(order.pk, amount, method)

    try:
        payment = Payment.objects.create(
            order=order,
            amount=amount,
            method=method,
            payment_type=Payment.TYPE_DEPOSIT,
            status=initial_status,
            note=clean_note,
            request_key=request_key,
            payload_fingerprint=fingerprint,
            received_by=actor,
            confirmed_by=confirmed_by,
            confirmed_at=confirmed_at,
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
            "status": initial_status,
            "payment_id": payment.pk,
            "note": clean_note,
        },
    )

    pct = round((amount / invoice_total) * Decimal("100"))
    notify_managers(
        title=f"Khách đã cọc trước {amount:,.0f} ₫ ({pct}%) – Phiếu {order.code}",
        message=(
            f"Khách hàng {order.customer.full_name} (xe {order.vehicle.plate_normalized}) "
            f"vừa chuyển khoản đặt cọc {amount:,.0f} ₫ (~{pct}% tổng hóa đơn {invoice_total:,.0f} ₫). "
            f"Nội dung: {clean_note}. Vui lòng kiểm tra và xác nhận khoản cọc."
        ),
        link=reverse("workshop:order_detail", args=[order.pk]),
        icon="bi-cash-coin",
        color="warning" if initial_status == Payment.STATUS_PENDING else "success",
        send_email=True,
    )

    return payment


@transaction.atomic
def confirm_deposit(*, actor, payment_id, decision="CONFIRMED", note=""):
    """
    Quản lý xác nhận (CONFIRMED) hoặc từ chối (REJECTED) khoản tiền đặt cọc chuyển khoản của khách.
    Sau khi CONFIRMED, khoản cọc mới chính thức được cộng vào _calc_total_paid và doanh thu.
    """
    if actor.role != "manager" and not getattr(actor, "is_superuser", False):
        raise BusinessError("Chỉ quản lý mới có quyền xác nhận tiền đặt cọc.", code="FORBIDDEN", status=403)

    if decision not in (Payment.STATUS_CONFIRMED, Payment.STATUS_REJECTED):
        raise BusinessError("Quyết định xác nhận cọc không hợp lệ.", code="INVALID_DECISION")

    try:
        payment = Payment.objects.select_for_update().select_related("order__customer__user", "order__vehicle").get(pk=payment_id)
    except Payment.DoesNotExist:
        raise BusinessError("Không tìm thấy giao dịch đặt cọc.", code="NOT_FOUND", status=404)

    order = RepairOrder.objects.select_for_update().get(pk=payment.order_id)

    if payment.payment_type != Payment.TYPE_DEPOSIT:
        raise BusinessError("Giao dịch này không phải là khoản đặt cọc.", code="INVALID_TYPE")

    if payment.status != Payment.STATUS_PENDING:
        raise BusinessError(
            f"Khoản đặt cọc này đã ở trạng thái '{payment.get_status_display()}', không thể xử lý lại.",
            code="ALREADY_PROCESSED",
        )

    now = timezone.now()
    clean_note = (note or "").strip()

    if decision == Payment.STATUS_CONFIRMED:
        invoice_total = _calc_invoice_total(order)
        total_paid = _calc_total_paid(order)
        remaining = invoice_total - total_paid
        if payment.amount > remaining:
            raise BusinessError(
                f"Số tiền cọc ({payment.amount:,.0f} VND) vượt quá số dư còn thiếu ({remaining:,.0f} VND).",
                code="AMOUNT_EXCEEDS_REMAINING",
            )
        payment.status = Payment.STATUS_CONFIRMED
        payment.confirmed_by = actor
        payment.confirmed_at = now
        if clean_note:
            payment.note = f"{payment.note} | QL xác nhận: {clean_note}".strip(" |")
        payment.save(update_fields=["status", "confirmed_by", "confirmed_at", "note"])

        log_event(
            actor=actor,
            action="DEPOSIT_CONFIRMED",
            order=order,
            details={"payment_id": payment.pk, "amount": str(payment.amount), "note": clean_note},
        )

        if order.customer and order.customer.user:
            notify_user(
                recipient=order.customer.user,
                title=f"Đã xác nhận tiền đặt cọc {payment.amount:,.0f} ₫ – Phiếu {order.code}",
                message=(
                    f"Gara đã nhận và xác nhận khoản chuyển khoản đặt cọc {payment.amount:,.0f} ₫ "
                    f"cho xe {order.vehicle.plate_normalized} (Phiếu {order.code})."
                ),
                link=reverse("workshop:order_detail", args=[order.pk]),
                icon="bi-patch-check-fill",
                color="success",
                send_email=True,
            )
    else:
        payment.status = Payment.STATUS_REJECTED
        payment.confirmed_by = actor
        payment.confirmed_at = now
        if clean_note:
            payment.note = f"{payment.note} | Lý do từ chối: {clean_note}".strip(" |")
        payment.save(update_fields=["status", "confirmed_by", "confirmed_at", "note"])

        log_event(
            actor=actor,
            action="DEPOSIT_REJECTED",
            order=order,
            details={"payment_id": payment.pk, "amount": str(payment.amount), "reason": clean_note},
        )

        if order.customer and order.customer.user:
            notify_user(
                recipient=order.customer.user,
                title=f"Chưa xác nhận được khoản cọc – Phiếu {order.code}",
                message=(
                    f"Yêu cầu đặt cọc {payment.amount:,.0f} ₫ cho xe {order.vehicle.plate_normalized} "
                    f"chưa được xác nhận. {clean_note or 'Vui lòng kiểm tra lại giao dịch hoặc liên hệ gara.'}"
                ),
                link=reverse("workshop:order_detail", args=[order.pk]),
                icon="bi-exclamation-triangle-fill",
                color="danger",
                send_email=True,
            )

    return payment


@transaction.atomic
def refund_order_deposits(*, actor, order, reason=""):
    """
    Xử lý hoàn cọc (REFUNDED) cho toàn bộ các khoản đặt cọc của phiếu khi hủy phiếu trước sửa chữa.
    Trả về tổng số tiền cọc đã được đánh dấu hoàn trả.
    """
    now = timezone.now()
    refunded_total = Decimal(0)

    deposits = order.payments.select_for_update().filter(
        payment_type=Payment.TYPE_DEPOSIT,
        status__in=[Payment.STATUS_CONFIRMED, Payment.STATUS_PENDING],
    )

    for dep in deposits:
        if dep.status == Payment.STATUS_CONFIRMED:
            dep.status = Payment.STATUS_REFUNDED
            refunded_total += dep.amount
            dep.note = f"{dep.note} | Đã hoàn cọc khi hủy phiếu: {reason}".strip(" |")
        else:
            dep.status = Payment.STATUS_REJECTED
            dep.note = f"{dep.note} | Hủy yêu cầu cọc do hủy phiếu: {reason}".strip(" |")
        dep.confirmed_by = actor
        dep.confirmed_at = now
        dep.save(update_fields=["status", "note", "confirmed_by", "confirmed_at"])

    if refunded_total > 0:
        log_event(
            actor=actor,
            action="DEPOSIT_REFUNDED",
            order=order,
            details={"refunded_amount": str(refunded_total), "reason": reason},
        )

    return refunded_total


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
            payment_type=Payment.TYPE_SETTLEMENT,
            status=Payment.STATUS_CONFIRMED,
            request_key=request_key,
            payload_fingerprint=fingerprint,
            received_by=actor,
            confirmed_by=actor,
            confirmed_at=timezone.now(),
        )
    except IntegrityError:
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
    - Tự động cập nhật lịch nhắc bảo dưỡng định kỳ (+5.000 km hoặc +6 tháng) cho xe và gửi thông báo/Email.
    """
    if actor.role != "manager":
        raise BusinessError("Chỉ quản lý bàn giao xe.", code="FORBIDDEN", status=403)

    # Khóa order
    order = RepairOrder.objects.select_for_update().select_related("vehicle", "customer__user").get(pk=order.pk)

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

    # Cập nhật lịch bảo dưỡng định kỳ kế tiếp cho xe (+5.000 km và +6 tháng)
    vehicle = order.vehicle
    next_odo = (order.received_odometer or 0) + 5000
    next_date = (timezone.now() + timedelta(days=180)).date()
    if hasattr(vehicle, "last_service_odometer"):
        vehicle.last_service_odometer = order.received_odometer or 0
        vehicle.next_service_odometer = next_odo
        vehicle.next_service_date = next_date
        vehicle.save(update_fields=["last_service_odometer", "next_service_odometer", "next_service_date"])

    log_event(
        actor=actor,
        action="VEHICLE_DELIVERED",
        order=order,
        after_state=RepairOrder.STATUS_DELIVERED,
        details={
            "recipient": recipient_name,
            "next_service_odometer": next_odo,
            "next_service_date": str(next_date),
        },
    )

    if order.customer and order.customer.user:
        pdf_attachments = []
        try:
            from .pdf_invoice import generate_invoice_pdf
            pdf_filename, pdf_bytes = generate_invoice_pdf(order, handover=handover)
            pdf_attachments.append((pdf_filename, pdf_bytes, "application/pdf"))
        except Exception:
            pdf_attachments = []

        notify_user(
            recipient=order.customer.user,
            title=f"Hóa đơn dịch vụ & Bàn giao xe {vehicle.plate_normalized} – Phiếu {order.code}",
            message=(
                f"Xe {vehicle.plate_normalized} (Phiếu {order.code}) đã được bàn giao cho {recipient_name}.\n"
                f"Tổng hóa đơn đã quyết toán: {total_paid:,.0f} đ.\n"
                f"Mốc bảo dưỡng định kỳ tiếp theo: tại {next_odo:,} km hoặc ngày {next_date.strftime('%d/%m/%Y')}.\n"
                f"Hóa đơn dịch vụ chi tiết (PDF) được đính kèm trong email này."
            ),
            link=reverse("workshop:order_detail", args=[order.pk]),
            icon="bi-car-front-fill",
            color="success",
            send_email=True,
            attachments=pdf_attachments,
        )

    return handover
