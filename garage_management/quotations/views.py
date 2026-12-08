"""
quotations/views.py – Views stub cho G2 Sprint 2 (US-12, 13).
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render

from accounts.permissions import require_manager, require_staff
from garage_management.api_utils import BusinessError
from workshop.models import RepairOrder

from .models import Quotation


@require_staff
def quotation_list_view(request, order_id):
    order = get_object_or_404(RepairOrder, pk=order_id)
    quotations = order.quotations.prefetch_related("lines").order_by("-created_at")
    return render(request, "quotations/quotation_list.html", {
        "order": order,
        "quotations": quotations,
    })


@require_staff
def quotation_create_view(request, order_id):
    """
    Kỹ thuật viên hoặc Quản lý lập báo giá gốc (hoặc bổ sung) và gửi trực tiếp cho khách hàng
    (không bắt buộc tạo bản nháp rỗng trước).
    """
    from catalog.models import CatalogItem
    from .forms import QuotationForm
    from .services import create_and_send_quotation, create_quotation

    order = get_object_or_404(
        RepairOrder.objects.select_related("vehicle", "customer"),
        pk=order_id,
    )
    initial_kind = (
        Quotation.KIND_SUPPLEMENT
        if order.status == RepairOrder.STATUS_REPAIRING
        else Quotation.KIND_BASE
    )
    form = QuotationForm(request.POST or None, initial={"kind": initial_kind})
    catalog_items = CatalogItem.objects.filter(is_active=True).order_by("kind", "-is_mandatory", "name")

    # Lấy kết quả kiểm tra của KTV (nếu có) để tham chiếu ngay khi lập báo giá gốc
    inspection_task = (
        order.tasks.filter(kind="INSPECTION")
        .select_related("inspection_result")
        .first()
    )
    inspection_result = getattr(inspection_task, "inspection_result", None) if inspection_task else None
    proposed_dict = {}
    if inspection_result and getattr(inspection_result, "proposed_items", None):
        for p in inspection_result.proposed_items:
            try:
                proposed_dict[int(p["item_id"])] = p
            except (KeyError, ValueError, TypeError):
                pass

    if request.method == "POST" and form.is_valid():
        kind = form.cleaned_data["kind"]
        submit_mode = request.POST.get("submit_mode", "send_now")
        selected_ids = request.POST.getlist("selected_catalog_ids")

        items_data = []
        for cid in selected_ids:
            qty = request.POST.get(f"quantity_{cid}", 1)
            # Trạng thái bắt buộc: nếu checkbox mandatory_{cid} được check -> True, ngược lại -> False
            is_mandatory = (request.POST.get(f"mandatory_{cid}") == "1")
            items_data.append({
                "catalog_item_id": cid,
                "quantity": int(qty) if str(qty).isdigit() and int(qty) > 0 else 1,
                "is_mandatory": is_mandatory,
            })

        try:
            if submit_mode == "draft_only":
                quote = create_quotation(actor=request.user, order=order, kind=kind)
                if items_data:
                    from .services import add_multiple_quotation_lines
                    add_multiple_quotation_lines(actor=request.user, quotation_id=quote.pk, items_data=items_data)
                messages.info(request, f"Đã tạo báo giá #{quote.pk}.")
            else:
                quote = create_and_send_quotation(
                    actor=request.user,
                    order=order,
                    kind=kind,
                    items_data=items_data,
                )
                messages.success(
                    request,
                    f"Đã lập {quote.get_kind_display().lower()} #{quote.pk} và gửi trực tiếp cho khách hàng {order.customer.full_name}!"
                )
            return redirect("quotations:quotation_detail", pk=quote.pk)
        except BusinessError as e:
            messages.error(request, e.message)

    return render(request, "quotations/quotation_form.html", {
        "form": form,
        "order": order,
        "catalog_items": catalog_items,
        "inspection_result": inspection_result,
        "proposed_dict": proposed_dict,
    })


@login_required
def quotation_detail_view(request, pk):
    from catalog.models import CatalogItem
    quote = get_object_or_404(Quotation.objects.select_related("order__customer", "order__vehicle"), pk=pk)

    # Kiểm tra quyền: manager, technician hoặc đúng khách hàng
    if request.user.role == "customer":
        if not hasattr(request.user, "customer_profile") or quote.order.customer_id != request.user.customer_profile.id:
            messages.error(request, "Bạn không có quyền xem báo giá này.")
            return redirect("core:home")

    catalog_items = None
    if quote.status == Quotation.STATUS_DRAFT and request.user.role in ("manager", "technician"):
        catalog_items = CatalogItem.objects.filter(is_active=True).order_by("kind", "name")

    return render(request, "quotations/quotation_detail.html", {
        "quote": quote,
        "catalog_items": catalog_items,
    })


@require_staff
def quotation_add_line_view(request, pk):
    """US-12: Thêm dòng vào báo giá nháp."""
    from .services import add_quotation_line

    if request.method == "POST":
        catalog_item_id = request.POST.get("catalog_item_id")
        quantity = request.POST.get("quantity", 1)
        unit_price = request.POST.get("unit_price") or None
        try:
            add_quotation_line(
                actor=request.user,
                quotation_id=pk,
                catalog_item_id=catalog_item_id,
                quantity=quantity,
                unit_price=unit_price,
            )
            messages.success(request, "Đã thêm hạng mục vào báo giá.")
        except BusinessError as e:
            messages.error(request, e.message)
    return redirect("quotations:quotation_detail", pk=pk)


@require_staff
def quotation_remove_line_view(request, pk, line_id):
    """US-12: Xóa dòng khỏi báo giá nháp."""
    from .services import remove_quotation_line

    if request.method == "POST":
        try:
            remove_quotation_line(actor=request.user, line_id=line_id)
            messages.success(request, "Đã xóa dòng khỏi báo giá.")
        except BusinessError as e:
            messages.error(request, e.message)
    return redirect("quotations:quotation_detail", pk=pk)


@require_staff
def quotation_update_line_view(request, pk, line_id):
    """Cập nhật số lượng và/hoặc đơn giá cho dòng báo giá nháp."""
    from .services import update_quotation_line
    if request.method == "POST":
        quantity = request.POST.get("quantity")
        unit_price = request.POST.get("unit_price")
        try:
            update_quotation_line(
                actor=request.user,
                line_id=line_id,
                quantity=quantity,
                unit_price=unit_price,
            )
            messages.success(request, "Đã cập nhật hạng mục báo giá thành công.")
        except BusinessError as e:
            messages.error(request, e.message)
    return redirect("quotations:quotation_detail", pk=pk)


@require_staff
def quotation_add_multiple_lines_view(request, pk):
    """Thêm nhiều dịch vụ / linh kiện vào báo giá nháp cùng một lúc."""
    from .services import add_multiple_quotation_lines
    if request.method == "POST":
        item_ids = request.POST.getlist("selected_catalog_ids")
        if not item_ids:
            messages.warning(request, "Vui lòng chọn ít nhất một dịch vụ hoặc linh kiện.")
            return redirect("quotations:quotation_detail", pk=pk)

        items_data = []
        for cid in item_ids:
            qty = request.POST.get(f"quantity_{cid}", 1)
            items_data.append({
                "catalog_item_id": cid,
                "quantity": int(qty) if str(qty).isdigit() and int(qty) > 0 else 1,
            })

        try:
            added = add_multiple_quotation_lines(
                actor=request.user,
                quotation_id=pk,
                items_data=items_data,
            )
            if request.POST.get("send_immediately") == "1":
                from .services import send_quotation
                send_quotation(actor=request.user, quotation_id=pk)
                messages.success(
                    request,
                    f"Đã thêm {len(added)} hạng mục và gửi báo giá trực tiếp cho khách hàng!"
                )
            else:
                messages.success(request, f"Đã thêm thành công {len(added)} hạng mục vào báo giá.")
        except BusinessError as e:
            messages.error(request, e.message)
    return redirect("quotations:quotation_detail", pk=pk)


@require_staff
def quotation_send_view(request, pk):
    from .services import send_quotation
    if request.method == "POST":
        try:
            send_quotation(actor=request.user, quotation_id=pk)
            messages.success(request, "Đã gửi báo giá cho khách hàng.")
        except BusinessError as e:
            messages.error(request, e.message)
    return redirect("quotations:quotation_detail", pk=pk)


@login_required
def quotation_decide_view(request, pk):
    """US-13: Duyệt / từ chối báo giá (khách hàng hoặc quản lý trực tiếp)."""
    from .services import decide_quotation
    if request.method == "POST":
        decision = request.POST.get("decision", "")
        note = request.POST.get("note", "")
        channel = request.POST.get("channel", "PORTAL")
        confirmed_person = request.POST.get("confirmed_person", "")
        accepted_lines = request.POST.getlist("accepted_lines") if "accepted_lines" in request.POST else None
        try:
            decide_quotation(
                actor=request.user,
                quotation_id=pk,
                decision=decision,
                note=note,
                channel=channel,
                confirmed_person=confirmed_person,
                accepted_line_ids=accepted_lines,
            )
            messages.success(request, f"Đã ghi nhận quyết định ({'Chấp thuận' if decision == 'ACCEPTED' else 'Từ chối'}).")
        except BusinessError as e:
            messages.error(request, e.message)
    return redirect("quotations:quotation_detail", pk=pk)


@login_required
def quotation_print_view(request, pk):
    """In / Xuất PDF Báo giá sửa chữa & bảo dưỡng."""
    quote = get_object_or_404(
        Quotation.objects.select_related("order__customer", "order__vehicle", "created_by", "decided_by"),
        pk=pk,
    )
    if request.user.role == "customer":
        if not hasattr(request.user, "customer_profile") or quote.order.customer_id != request.user.customer_profile.id:
            messages.error(request, "Bạn không có quyền xem báo giá này.")
            return redirect("core:home")

    inspection_task = (
        quote.order.tasks.filter(kind="INSPECTION")
        .select_related("inspection_result")
        .first()
    )
    inspection_result = getattr(inspection_task, "inspection_result", None) if inspection_task else None

    return render(request, "quotations/quotation_print.html", {
        "quote": quote,
        "lines": quote.lines.all(),
        "inspection_result": inspection_result,
    })


