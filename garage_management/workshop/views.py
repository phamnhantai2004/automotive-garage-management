"""
workshop/views.py – Views cho G2 Sprint 2 (US-10, 11, 14).
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from accounts.permissions import require_manager
from garage_management.api_utils import BusinessError

from .models import RepairOrder, WorkTask
from .selectors import (
    get_completed_tasks_for_technician,
    get_open_orders,
    get_order_by_id,
    get_tasks_for_technician,
)


@login_required
def order_list_view(request):
    """Danh sách phiếu sửa chữa."""
    if request.user.role == "customer":
        messages.error(request, "Bạn không có quyền truy cập.")
        return redirect("core:home")
    orders = get_open_orders()
    paginator = Paginator(orders, 20)
    page = paginator.get_page(request.GET.get("page"))
    return render(request, "workshop/order_list.html", {"page": page})


@login_required
def order_detail_view(request, pk):
    """
    Chi tiết phiếu sửa chữa.
    - Quản lý: toàn quyền.
    - Kỹ thuật viên: xem phiếu và công việc.
    - Khách hàng: xem phiếu và tiến độ của chính xe mình (US-17, US-21).
    """
    from accounts.models import User
    from payments.models import Payment
    from payments.services import (
        _calc_invoice_total,
        _calc_pending_deposit,
        _calc_total_due,
        _calc_total_paid,
        calc_suggested_deposit,
    )

    order = get_order_by_id(pk)
    if not order:
        messages.error(request, "Không tìm thấy phiếu sửa chữa.")
        return redirect("core:home")

    if request.user.role == "customer":
        if not hasattr(request.user, "customer_profile") or order.customer_id != request.user.customer_profile.id:
            messages.error(request, "Bạn không có quyền truy cập phiếu này.")
            return redirect("core:home")

    tasks = order.tasks.all().prefetch_related("assignments__technician").order_by("id")
    quotations = order.quotations.prefetch_related("lines").order_by("-created_at")
    payments = order.payments.select_related("received_by", "confirmed_by").order_by("-paid_at")
    completion_checks = order.completion_checks.all().order_by("-checked_at")
    audit_events = order.audit_events.select_related("actor").order_by("-created_at")

    total_due = _calc_total_due(order)
    invoice_total = _calc_invoice_total(order)
    total_paid = _calc_total_paid(order)
    pending_deposit = _calc_pending_deposit(order)
    remaining_balance = max((total_due if total_due > 0 else invoice_total) - total_paid, 0)
    remaining_after_pending = max(remaining_balance - pending_deposit, 0)
    suggested_deposit_30 = min(calc_suggested_deposit(invoice_total, 30), remaining_after_pending)
    has_deposit = payments.filter(payment_type=Payment.TYPE_DEPOSIT, status=Payment.STATUS_CONFIRMED).exists()
    pending_deposits = payments.filter(payment_type=Payment.TYPE_DEPOSIT, status=Payment.STATUS_PENDING)
    has_pending_deposit = pending_deposit > 0
    can_deposit = (
        order.status not in (RepairOrder.STATUS_CANCELLED, RepairOrder.STATUS_DELIVERED)
        and invoice_total > 0
        and remaining_after_pending > 0
        and not has_pending_deposit
    )

    # Kiểm tra điều kiện hủy (US-23): cho phép hủy trước khi REPAIR bắt đầu (nếu có cọc sẽ tự động hoàn cọc)
    can_cancel = False
    if request.user.role == "manager" and order.status in (
        RepairOrder.STATUS_RECEIVED,
        RepairOrder.STATUS_INSPECTING,
        RepairOrder.STATUS_WAITING_APPROVAL,
        RepairOrder.STATUS_REPAIRING,
    ):
        has_started_repair = order.tasks.filter(
            kind=WorkTask.KIND_REPAIR,
            status__in=[WorkTask.STATUS_IN_PROGRESS, WorkTask.STATUS_DONE]
        ).exists()
        has_settlement = payments.filter(
            payment_type=Payment.TYPE_SETTLEMENT,
            status=Payment.STATUS_CONFIRMED,
        ).exists()
        can_cancel = not has_started_repair and not has_settlement

    # Kỹ thuật viên đang hoạt động cho form phân công
    active_technicians = User.objects.filter(role=User.ROLE_TECHNICIAN, is_active=True)

    return render(request, "workshop/order_detail.html", {
        "order": order,
        "tasks": tasks,
        "quotations": quotations,
        "payments": payments,
        "completion_checks": completion_checks,
        "audit_events": audit_events,
        "total_due": total_due,
        "invoice_total": invoice_total,
        "total_paid": total_paid,
        "pending_deposit": pending_deposit,
        "pending_deposits": pending_deposits,
        "remaining_balance": remaining_balance,
        "remaining_after_pending": remaining_after_pending,
        "suggested_deposit_30": suggested_deposit_30,
        "has_deposit": has_deposit,
        "has_pending_deposit": has_pending_deposit,
        "can_deposit": can_deposit,
        "can_cancel": can_cancel,
        "active_technicians": active_technicians,
    })


@require_manager
def receive_vehicle_view(request):
    """US-10: Tiếp nhận xe (từ lịch hẹn, xe có sẵn hoặc khách vãng lai mới)."""
    from appointments.models import Appointment
    from customers.models import Vehicle
    from .forms import ReceiveVehicleForm
    from .services import receive_vehicle

    initial = {}
    selected_appt = None
    selected_vehicle = None

    appt_id = request.GET.get("appointment_id")
    veh_id = request.GET.get("vehicle_id")

    if appt_id:
        try:
            selected_appt = Appointment.objects.select_related("vehicle__customer", "slot").get(pk=appt_id)
            initial["receive_type"] = "appointment"
            initial["appointment_id"] = selected_appt.pk
            initial["request_text"] = selected_appt.need
            selected_vehicle = selected_appt.vehicle
        except Appointment.DoesNotExist:
            pass
    elif veh_id:
        try:
            selected_vehicle = Vehicle.objects.select_related("customer").get(pk=veh_id)
            initial["receive_type"] = "existing_vehicle"
            initial["vehicle_id"] = selected_vehicle.pk
        except Vehicle.DoesNotExist:
            pass

    form = ReceiveVehicleForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        try:
            receive_type = form.cleaned_data["receive_type"]
            appt_id = form.cleaned_data.get("appointment_id") if receive_type == "appointment" else None
            vehicle_id = form.cleaned_data.get("vehicle_id") if receive_type == "existing_vehicle" else None

            customer_data = None
            if receive_type == "new_walkin":
                customer_data = {
                    "plate_raw": form.cleaned_data.get("walkin_plate"),
                    "full_name": form.cleaned_data.get("walkin_customer_name"),
                    "phone": form.cleaned_data.get("walkin_customer_phone"),
                    "brand": form.cleaned_data.get("walkin_brand"),
                    "model": form.cleaned_data.get("walkin_model"),
                    "manufacture_year": form.cleaned_data.get("walkin_year"),
                }

            tech = form.cleaned_data.get("technician_id")
            technician_id = tech.pk if tech else None

            order = receive_vehicle(
                actor=request.user,
                appointment_id=appt_id,
                vehicle_id=vehicle_id,
                customer_data=customer_data,
                received_odometer=form.cleaned_data["received_odometer"],
                initial_condition=form.cleaned_data["initial_condition"],
                request_text=form.cleaned_data["request_text"],
                technician_id=technician_id,
            )
            messages.success(request, f"Đã tiếp nhận xe thành công. Mã phiếu: {order.code}.")
            return redirect("workshop:order_detail", pk=order.pk)
        except BusinessError as e:
            messages.error(request, e.message)

    # Danh sách xe và lịch đã xác nhận để chọn nhanh
    confirmed_appointments = Appointment.objects.filter(status="CONFIRMED").select_related("vehicle__customer", "slot")
    existing_vehicles = Vehicle.objects.filter(is_active=True).select_related("customer")

    return render(request, "workshop/receive_vehicle.html", {
        "form": form,
        "selected_appt": selected_appt,
        "selected_vehicle": selected_vehicle,
        "confirmed_appointments": confirmed_appointments,
        "existing_vehicles": existing_vehicles,
    })


@require_manager
def assign_task_view(request, pk):
    """US-14: Phân công kỹ thuật viên cho một hoặc tất cả công việc của phiếu."""
    from .services import assign_task

    order = get_object_or_404(RepairOrder, pk=pk)

    if request.method == "POST":
        task_id = request.POST.get("task_id")
        technician_id = request.POST.get("technician_id")
        due_at = request.POST.get("due_at") or None
        reason = request.POST.get("reason", "")

        if not technician_id:
            messages.error(request, "Vui lòng chọn kỹ thuật viên.")
            return redirect("workshop:order_detail", pk=pk)

        try:
            if task_id and task_id != "all":
                # Phân công cho một task cụ thể
                assign_task(
                    actor=request.user,
                    task_id=task_id,
                    technician_id=technician_id,
                    due_at=due_at,
                    reason=reason,
                )
                messages.success(request, "Đã phân công kỹ thuật viên thành công.")
            else:
                # Phân công cho toàn bộ công việc mở của phiếu
                open_tasks = order.tasks.filter(
                    status__in=[WorkTask.STATUS_TODO, WorkTask.STATUS_IN_PROGRESS]
                )
                if not open_tasks.exists():
                    messages.warning(request, "Phiếu này hiện không có công việc nào đang chờ thực hiện để phân công.")
                else:
                    assigned_count = 0
                    for task in open_tasks:
                        assign_task(
                            actor=request.user,
                            task_id=task.pk,
                            technician_id=technician_id,
                            due_at=due_at,
                            reason=reason or f"Phân công cho toàn phiếu {order.code}",
                        )
                        assigned_count += 1
                    messages.success(
                        request,
                        f"Đã phân công kỹ thuật viên cho {assigned_count} công việc trong phiếu {order.code}."
                    )
        except BusinessError as e:
            messages.error(request, e.message)
        except Exception as e:
            messages.error(request, f"Lỗi phân công: {str(e)}")

    next_url = request.POST.get("next")
    if next_url:
        return redirect(next_url)
    return redirect("workshop:order_detail", pk=pk)


@require_manager
def order_cancel_view(request, pk):
    """US-23: Hủy phiếu trước sửa chữa."""
    from .forms import CancelOrderForm
    from .services import cancel_order

    order = get_object_or_404(RepairOrder, pk=pk)
    form = CancelOrderForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        try:
            cancel_order(
                actor=request.user,
                order_id=pk,
                cancel_reason=form.cleaned_data["cancel_reason"],
            )
            messages.success(request, f"Đã hủy phiếu {order.code} thành công.")
            return redirect("workshop:order_detail", pk=pk)
        except BusinessError as e:
            messages.error(request, e.message)

    return render(request, "workshop/order_cancel.html", {
        "form": form,
        "order": order,
    })


@require_manager
def order_completion_check_view(request, pk):
    """US-18: Kiểm tra hoàn tất sửa chữa."""
    from .forms import CompletionCheckForm
    from .services import record_completion_check

    order = get_object_or_404(RepairOrder, pk=pk)
    form = CompletionCheckForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        try:
            check = record_completion_check(
                actor=request.user,
                order_id=pk,
                result=form.cleaned_data["result"],
                notes=form.cleaned_data["notes"],
            )
            if check.result == "PASS":
                messages.success(request, f"Kiểm tra ĐẠT – Phiếu {order.code} đã sẵn sàng bàn giao (READY).")
            else:
                messages.warning(request, f"Kiểm tra KHÔNG ĐẠT – Phiếu {order.code} cần tiếp tục xử lý (REPAIRING).")
            return redirect("workshop:order_detail", pk=pk)
        except BusinessError as e:
            messages.error(request, e.message)

    return render(request, "workshop/completion_check_form.html", {
        "form": form,
        "order": order,
    })



@login_required
def task_list_view(request):
    """Danh sách công việc đang xử lý và danh mục công việc đã thực hiện của kỹ thuật viên."""
    if request.user.role not in ("technician", "manager") and not request.user.is_superuser:
        messages.error(request, "Không có quyền.")
        return redirect("core:home")

    tab = request.GET.get("tab", "active").strip()
    if tab not in ("active", "done", "all"):
        tab = "active"

    if request.user.role == "technician":
        active_qs = get_tasks_for_technician(request.user)
        done_qs = get_completed_tasks_for_technician(request.user)
        if tab == "done":
            tasks = done_qs
        elif tab == "all":
            from .models import TaskAssignment
            assigned_ids = TaskAssignment.objects.filter(
                technician=request.user, ended_at__isnull=True
            ).values_list("task_id", flat=True)
            tasks = (
                WorkTask.objects.filter(pk__in=assigned_ids)
                .select_related("order__vehicle", "order__customer")
                .order_by("-order__received_at", "-id")
            )
        else:
            tasks = active_qs
        active_count = active_qs.count()
        done_count = done_qs.count()
    else:
        base_qs = WorkTask.objects.select_related("order__vehicle", "order__customer")
        active_qs = base_qs.filter(status__in=[WorkTask.STATUS_TODO, WorkTask.STATUS_IN_PROGRESS]).order_by("-order__received_at")
        done_qs = base_qs.filter(status=WorkTask.STATUS_DONE).order_by("-completed_at", "-id")
        if tab == "done":
            tasks = done_qs
        elif tab == "all":
            tasks = base_qs.order_by("-order__received_at", "-id")
        else:
            tasks = active_qs
        active_count = active_qs.count()
        done_count = done_qs.count()

    paginator = Paginator(tasks, 20)
    page = paginator.get_page(request.GET.get("page"))
    return render(request, "workshop/task_list.html", {
        "page": page,
        "tab": tab,
        "active_count": active_count,
        "done_count": done_count,
    })


@login_required
def task_detail_view(request, pk):
    """Chi tiết công việc."""
    from accounts.models import User
    task = get_object_or_404(
        WorkTask.objects.select_related("order__vehicle", "order__customer").prefetch_related("assignments__technician"),
        pk=pk
    )
    active_technicians = User.objects.filter(role=User.ROLE_TECHNICIAN, is_active=True)
    return render(request, "workshop/task_detail.html", {
        "task": task,
        "active_technicians": active_technicians,
    })


@login_required
def task_start_view(request, pk):
    """Bắt đầu công việc REPAIR."""
    from .services import start_task
    if request.method == "POST":
        try:
            start_task(actor=request.user, task_id=pk)
            messages.success(request, "Đã bắt đầu công việc.")
        except BusinessError as e:
            messages.error(request, e.message)
    return redirect("workshop:task_detail", pk=pk)


@login_required
def task_progress_view(request, pk):
    """Cập nhật tiến độ công việc (hỗ trợ lưu tiến độ hoặc đánh dấu hoàn thành ngay)."""
    from .forms import TaskProgressForm
    from .services import complete_task, update_progress
    task = get_object_or_404(WorkTask, pk=pk)
    form = TaskProgressForm(request.POST or None, instance=task)
    if request.method == "POST" and form.is_valid():
        try:
            if request.POST.get("mark_done") == "1":
                complete_task(actor=request.user, task_id=pk, result=form.cleaned_data["result"])
                messages.success(
                    request,
                    "Đã hoàn thành công việc và lưu vào danh mục Công việc đã thực hiện."
                )
                return redirect(f"{reverse('workshop:task_list')}?tab=done")
            else:
                update_progress(actor=request.user, task_id=pk, result=form.cleaned_data["result"])
                messages.success(request, "Đã cập nhật tiến độ.")
                return redirect("workshop:task_detail", pk=pk)
        except BusinessError as e:
            messages.error(request, e.message)
    return render(request, "workshop/task_progress.html", {"form": form, "task": task})


@login_required
def task_bulk_complete_view(request):
    """Hoàn thành nhiều công việc REPAIR đã tích chọn cùng lúc."""
    from .services import complete_tasks_bulk

    next_url = request.POST.get("next") or reverse("workshop:task_list")
    if not next_url.startswith("/"):
        next_url = reverse("workshop:task_list")

    if request.method == "POST":
        task_ids = request.POST.getlist("task_ids")
        result = request.POST.get("result", "")
        try:
            completed = complete_tasks_bulk(actor=request.user, task_ids=task_ids, result=result)
            messages.success(
                request,
                f"Đã hoàn thành {len(completed)} công việc sửa chữa và lưu vào danh mục Công việc đã thực hiện."
            )
        except BusinessError as e:
            messages.error(request, e.message)
    return redirect(next_url)


@login_required
def task_complete_view(request, pk):
    """Hoàn thành công việc và chuyển vào danh mục công việc đã thực hiện."""
    from .services import complete_task
    if request.method == "POST":
        result = request.POST.get("result", "")
        try:
            complete_task(actor=request.user, task_id=pk, result=result)
            messages.success(
                request,
                "Công việc đã đổi sang trạng thái Hoàn thành và được lưu vào danh mục Công việc đã thực hiện."
            )
            next_url = request.POST.get("next")
            if next_url and next_url.startswith("/"):
                return redirect(next_url)
        except BusinessError as e:
            messages.error(request, e.message)
    return redirect("workshop:task_detail", pk=pk)


@login_required
def inspection_suggest_items_view(request, pk):
    """API nội bộ (Phương án C): Phân tích chẩn đoán bằng AI Gemini + Fallback Rule-Based."""
    import json
    from django.http import JsonResponse
    from .ai_recommender import suggest_items_from_inspection

    if request.method != "POST":
        return JsonResponse({"ok": False, "error": "Chỉ hỗ trợ phương thức POST."}, status=405)

    if request.user.role not in ("technician", "manager") and not request.user.is_superuser:
        return JsonResponse({"ok": False, "error": "Không có quyền sử dụng chức năng này."}, status=403)

    task = get_object_or_404(WorkTask.objects.select_related("order__vehicle"), pk=pk)

    try:
        if request.content_type and "application/json" in request.content_type:
            payload = json.loads(request.body.decode("utf-8") or "{}")
        else:
            payload = request.POST
    except json.JSONDecodeError:
        return JsonResponse({"ok": False, "error": "Dữ liệu JSON không hợp lệ."}, status=400)

    symptoms = (payload.get("symptoms") or "").strip()
    findings = (payload.get("findings") or "").strip()
    recommendations = (payload.get("recommendations") or "").strip()

    vehicle = task.order.vehicle
    vehicle_info = f"{vehicle.brand} {vehicle.model} ({vehicle.manufacture_year}) - {vehicle.plate_normalized}"

    result = suggest_items_from_inspection(
        symptoms=symptoms,
        findings=findings,
        recommendations=recommendations,
        vehicle_info=vehicle_info,
        odometer=task.order.received_odometer,
    )
    return JsonResponse({"ok": True, **result})


@login_required
def inspection_save_view(request, pk):
    """US-11: Lưu kết quả kiểm tra xe kèm đề xuất dịch vụ & phụ tùng (Bắt buộc / Tự chọn)."""
    from catalog.models import CatalogItem
    from .forms import InspectionResultForm
    from .services import save_inspection_result
    task = get_object_or_404(WorkTask.objects.select_related("order__appointment"), pk=pk)

    catalog_items = CatalogItem.objects.filter(is_active=True).order_by("kind", "-is_mandatory", "name")
    catalog_by_id = {item.pk: item for item in catalog_items}

    # Lấy thông tin triệu chứng ban đầu từ lịch hẹn hoặc tiếp nhận
    initial_data = {}
    proposed_dict = {}
    if hasattr(task, "inspection_result") and task.inspection_result:
        initial_data = {
            "symptoms": task.inspection_result.symptoms,
            "findings": task.inspection_result.findings,
            "recommendations": task.inspection_result.recommendations,
        }
        for p in (task.inspection_result.proposed_items or []):
            try:
                proposed_dict[int(p["item_id"])] = p
            except (KeyError, ValueError, TypeError):
                pass
    else:
        default_symptoms = ""
        if task.order.appointment and task.order.appointment.need:
            default_symptoms = task.order.appointment.need
        elif task.order.request:
            default_symptoms = task.order.request
        initial_data["symptoms"] = default_symptoms

    form = InspectionResultForm(request.POST or None, initial=initial_data)
    if request.method == "POST" and form.is_valid():
        # Thu thập danh sách dịch vụ và phụ tùng KTV đề xuất
        selected_catalog_ids = request.POST.getlist("proposed_catalog_ids")
        proposed_items = []
        for cid_str in selected_catalog_ids:
            if not str(cid_str).isdigit():
                continue
            cid = int(cid_str)
            item = catalog_by_id.get(cid)
            if not item:
                continue

            qty_val = request.POST.get(f"quantity_{cid}", 1)
            qty = int(qty_val) if str(qty_val).isdigit() and int(qty_val) > 0 else 1
            # Checkbox mandatory: nếu KTV đánh dấu là lỗi bắt buộc sửa/thay
            is_mandatory = (request.POST.get(f"mandatory_{cid}") == "1")
            note = request.POST.get(f"note_{cid}", "").strip()

            proposed_items.append({
                "item_id": cid,
                "code": item.code,
                "name": item.name,
                "kind": item.kind,
                "unit": item.unit,
                "reference_price": str(item.reference_price),
                "quantity": qty,
                "is_mandatory": is_mandatory,
                "note": note,
            })

        try:
            save_inspection_result(
                actor=request.user,
                task_id=pk,
                symptoms=form.cleaned_data["symptoms"],
                findings=form.cleaned_data["findings"],
                recommendations=form.cleaned_data["recommendations"],
                proposed_items=proposed_items,
            )
            messages.success(
                request,
                "Đã lưu kết quả kiểm tra & danh sách đề xuất. Bạn có thể xem hoặc gửi báo giá trực tiếp cho khách hàng!"
            )
            return redirect("quotations:quotation_create", order_id=task.order_id)
        except BusinessError as e:
            messages.error(request, e.message)

    return render(request, "workshop/inspection_form.html", {
        "form": form,
        "task": task,
        "catalog_items": catalog_items,
        "proposed_dict": proposed_dict,
    })


@login_required
def order_print_invoice_view(request, pk):
    """In / Xuất PDF Hóa đơn dịch vụ & Quyết toán phiếu sửa chữa."""
    from payments.models import Payment
    from payments.services import _calc_invoice_total, _calc_total_due, _calc_total_paid
    from quotations.models import Quotation, QuotationLine

    order = get_object_or_404(
        RepairOrder.objects.select_related("vehicle", "customer"),
        pk=pk,
    )
    if request.user.role == "customer":
        if not hasattr(request.user, "customer_profile") or order.customer_id != request.user.customer_profile.id:
            messages.error(request, "Bạn không có quyền truy cập hóa đơn này.")
            return redirect("core:home")

    accepted_lines = QuotationLine.objects.filter(
        quotation__order=order,
        quotation__status=Quotation.STATUS_ACCEPTED,
        is_accepted=True,
    ).select_related("quotation")

    confirmed_payments = order.payments.filter(status=Payment.STATUS_CONFIRMED).select_related("received_by", "confirmed_by").order_by("paid_at")
    total_due = _calc_total_due(order)
    invoice_total = _calc_invoice_total(order)
    total_paid = _calc_total_paid(order)
    remaining_balance = (total_due if total_due > 0 else invoice_total) - total_paid

    return render(request, "workshop/invoice_print.html", {
        "order": order,
        "accepted_lines": accepted_lines,
        "payments": confirmed_payments,
        "total_due": total_due if total_due > 0 else invoice_total,
        "total_paid": total_paid,
        "remaining_balance": remaining_balance,
    })

