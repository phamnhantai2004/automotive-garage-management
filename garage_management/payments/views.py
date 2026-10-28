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

