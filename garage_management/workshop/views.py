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
    payments = order.payments.all().order_by("-paid_at")
    completion_checks = order.completion_checks.all().order_by("-checked_at")
    audit_events = order.audit_events.select_related("actor").order_by("-created_at")

    total_due = _calc_total_due(order)
    invoice_total = _calc_invoice_total(order)
    total_paid = _calc_total_paid(order)
    remaining_balance = (total_due if total_due > 0 else invoice_total) - total_paid
    suggested_deposit_30 = min(calc_suggested_deposit(invoice_total, 30), max(remaining_balance, 0))
    has_deposit = payments.filter(payment_type=Payment.TYPE_DEPOSIT).exists()
    can_deposit = (
        order.status not in (RepairOrder.STATUS_CANCELLED, RepairOrder.STATUS_DELIVERED)
        and invoice_total > 0
        and remaining_balance > 0
    )

    # Kiểm tra điều kiện hủy (US-23)
    can_cancel = False
    if request.user.role == "manager" and order.status in (
        RepairOrder.STATUS_RECEIVED, RepairOrder.STATUS_INSPECTING, RepairOrder.STATUS_WAITING_APPROVAL
    ):
        has_started_repair = order.tasks.filter(
            kind=WorkTask.KIND_REPAIR,
            status__in=[WorkTask.STATUS_IN_PROGRESS, WorkTask.STATUS_DONE]
        ).exists()
        can_cancel = not has_started_repair and not payments.exists()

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
        "remaining_balance": remaining_balance,
        "suggested_deposit_30": suggested_deposit_30,
        "has_deposit": has_deposit,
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
def inspection_save_view(request, pk):
    """US-11: Lưu kết quả kiểm tra xe."""
    from .forms import InspectionResultForm
    from .services import save_inspection_result
    task = get_object_or_404(WorkTask.objects.select_related("order__appointment"), pk=pk)

    # Lấy thông tin triệu chứng ban đầu từ lịch hẹn hoặc tiếp nhận
    initial_data = {}
    if hasattr(task, "inspection_result") and task.inspection_result:
        initial_data = {
            "symptoms": task.inspection_result.symptoms,
            "findings": task.inspection_result.findings,
            "recommendations": task.inspection_result.recommendations,
        }
    else:
        # Tự động lấy đúng lời triệu chứng / nhu cầu mà khách đã mô tả khi đặt lịch hoặc quản lý ghi nhận lúc tiếp nhận
        default_symptoms = ""
        if task.order.appointment and task.order.appointment.need:
            default_symptoms = task.order.appointment.need
        elif task.order.request:
            default_symptoms = task.order.request
        initial_data["symptoms"] = default_symptoms

    form = InspectionResultForm(request.POST or None, initial=initial_data)
    if request.method == "POST" and form.is_valid():
        try:
            save_inspection_result(
                actor=request.user,
                task_id=pk,
                symptoms=form.cleaned_data["symptoms"],
                findings=form.cleaned_data["findings"],
                recommendations=form.cleaned_data["recommendations"],
            )
            messages.success(
                request,
                "Đã lưu kết quả kiểm tra. Bạn có thể lập báo giá gốc và gửi trực tiếp cho khách hàng ngay bên dưới."
            )
            return redirect("quotations:quotation_create", order_id=task.order_id)
        except BusinessError as e:
            messages.error(request, e.message)
    return render(request, "workshop/inspection_form.html", {"form": form, "task": task})
