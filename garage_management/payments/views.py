"""
payments/views.py – Views stub cho thanh toán và bàn giao (US-19, 20).
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render

from accounts.permissions import require_manager
from garage_management.api_utils import BusinessError
from workshop.models import RepairOrder


@require_manager
def payment_create_view(request, order_id):
    """US-19: Thu tiền."""
    from .forms import PaymentForm
    from .services import _calc_total_due, _calc_total_paid, record_payment

    order = get_object_or_404(RepairOrder, pk=order_id)
    total_due = _calc_total_due(order)
    total_paid = _calc_total_paid(order)
    remaining_due = total_due - total_paid

    initial = {"amount": remaining_due if remaining_due > 0 else 0}
    form = PaymentForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        try:
            payment = record_payment(
                actor=request.user,
                order=order,
                amount=form.cleaned_data["amount"],
                method=form.cleaned_data["method"],
                request_key=form.cleaned_data["request_key"],
            )
            messages.success(request, f"Đã ghi nhận thanh toán {payment.amount:,.0f} VND thành công.")
            return redirect("workshop:order_detail", pk=order_id)
        except BusinessError as e:
            messages.error(request, e.message)
    return render(request, "payments/payment_form.html", {
        "form": form,
        "order": order,
        "total_due": total_due,
        "total_paid": total_paid,
        "remaining_due": remaining_due,
    })



@require_manager
def handover_view(request, order_id):
    """US-20: Bàn giao xe."""
    from .forms import HandoverForm
    from .services import handover_vehicle, _calc_total_due, _calc_total_paid

    order = get_object_or_404(RepairOrder, pk=order_id)
    total_due = _calc_total_due(order)
    total_paid = _calc_total_paid(order)
    remaining_due = total_due - total_paid

    initial = {"recipient_name": order.customer.full_name if order.customer else ""}
    form = HandoverForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        try:
            handover_vehicle(
                actor=request.user,
                order=order,
                recipient_name=form.cleaned_data["recipient_name"],
                notes=form.cleaned_data.get("notes", ""),
            )
            messages.success(request, "Đã bàn giao xe thành công.")
            return redirect("workshop:order_detail", pk=order_id)
        except BusinessError as e:
            messages.error(request, e.message)
    return render(request, "payments/handover_form.html", {
        "form": form,
        "order": order,
        "total_due": total_due,
        "total_paid": total_paid,
        "remaining_due": remaining_due,
    })


@login_required
def customer_deposit_view(request, order_id):
    """
    Khách hàng đặt cọc trước ~30% tổng tiền hóa đơn bằng Chuyển khoản
    và tự động gửi thông báo về cho Quản lý.
    """
    from .forms import CustomerDepositForm
    from .services import (
        _calc_invoice_total,
        _calc_total_paid,
        calc_suggested_deposit,
        record_customer_deposit,
    )

    order = get_object_or_404(
        RepairOrder.objects.select_related("customer", "vehicle"),
        pk=order_id,
    )

    is_owner_customer = (
        request.user.role == "customer"
        and hasattr(request.user, "customer_profile")
        and order.customer_id == request.user.customer_profile.id
    )
    is_manager_or_admin = (
        request.user.role == "manager" or getattr(request.user, "is_superuser", False)
    )
    if not (is_owner_customer or is_manager_or_admin):
        messages.error(request, "Bạn không có quyền truy cập chức năng đặt cọc của phiếu này.")
        return redirect("core:home")

    invoice_total = _calc_invoice_total(order)
    total_paid = _calc_total_paid(order)
    remaining_due = max(invoice_total - total_paid, 0)

    suggested_30 = min(calc_suggested_deposit(invoice_total, 30), remaining_due)
    suggested_40 = min(calc_suggested_deposit(invoice_total, 40), remaining_due)
    suggested_50 = min(calc_suggested_deposit(invoice_total, 50), remaining_due)

    default_transfer_note = f"COC {order.code} {order.vehicle.plate_normalized}"
    initial = {
        "amount": suggested_30 if suggested_30 > 0 else remaining_due,
        "note": default_transfer_note,
    }

    form = CustomerDepositForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        try:
            payment = record_customer_deposit(
                actor=request.user,
                order=order,
                amount=form.cleaned_data["amount"],
                request_key=form.cleaned_data["request_key"],
                note=form.cleaned_data.get("note", ""),
            )
            messages.success(
                request,
                f"Đã xác nhận chuyển khoản đặt cọc trước {payment.amount:,.0f} ₫ thành công! "
                f"Thông báo đã được gửi đến Quản lý gara."
            )
            return redirect("workshop:order_detail", pk=order.pk)
        except BusinessError as e:
            messages.error(request, e.message)

    return render(request, "payments/deposit_form.html", {
        "form": form,
        "order": order,
        "invoice_total": invoice_total,
        "total_paid": total_paid,
        "remaining_due": remaining_due,
        "suggested_30": suggested_30,
        "suggested_40": suggested_40,
        "suggested_50": suggested_50,
        "default_transfer_note": default_transfer_note,
    })


