"""
workshop/services.py – Business logic cho tiếp nhận, phân công, kiểm tra.
"""

from django.db import transaction
from django.utils import timezone

from audit.services import log_event
from garage_management.api_utils import BusinessError

from .models import (
    InspectionResult,
    RepairOrder,
    TaskAssignment,
    WorkTask,
)


@transaction.atomic
def receive_vehicle(*, actor, appointment_id=None, vehicle_id=None,
                    customer_data=None, received_odometer, initial_condition, request_text,
                    technician_id=None):
    """
    US-10: Tiếp nhận xe.
    - Từ lịch CONFIRMED hoặc walk-in.
    - Tạo RepairOrder + INSPECTION WorkTask trong cùng atomic.
    - Một xe chỉ có một phiếu mở.
    """
    from appointments.models import Appointment
    from customers.models import CustomerProfile, Vehicle

    if actor.role != "manager":
        raise BusinessError("Chỉ quản lý mới tiếp nhận xe.", code="FORBIDDEN", status=403)

    if appointment_id:
        # Tiếp nhận từ lịch hẹn
        try:
            appt = Appointment.objects.select_for_update().get(pk=appointment_id)
        except Appointment.DoesNotExist:
            raise BusinessError("Không tìm thấy lịch hẹn.", code="NOT_FOUND", status=404)

        if appt.status != Appointment.STATUS_CONFIRMED:
            raise BusinessError("Lịch hẹn phải ở trạng thái Đã xác nhận.", code="INVALID_STATUS")

        vehicle = Vehicle.objects.select_for_update().get(pk=appt.vehicle_id)
        customer_profile = vehicle.customer

        # Đổi trạng thái lịch sang RECEIVED
        appt.status = Appointment.STATUS_RECEIVED
        appt.save(update_fields=["status", "updated_at"])

    elif vehicle_id:
        # Walk-in từ xe đã có
        vehicle = Vehicle.objects.select_for_update().get(pk=vehicle_id)
        customer_profile = vehicle.customer
        appt = None
    elif customer_data:
        # Walk-in khách mới / xe mới hoàn toàn
        plate_raw = customer_data.get("plate_raw", "")
        norm_plate = Vehicle.normalize_plate(plate_raw)
        if not norm_plate:
            raise BusinessError("Biển số xe không hợp lệ.", code="INVALID_PLATE")

        # Tìm hoặc tạo xe
        vehicle = Vehicle.objects.filter(plate_normalized=norm_plate).first()
        if vehicle:
            vehicle = Vehicle.objects.select_for_update().get(pk=vehicle.pk)
            customer_profile = vehicle.customer
        else:
            cust_name = customer_data.get("full_name", "").strip() or "Khách vãng lai"
            cust_phone = customer_data.get("phone", "").strip() or "0000000000"
            customer_profile = CustomerProfile.objects.create(
                user=None,
                full_name=cust_name,
                phone=cust_phone,
                address=customer_data.get("address", ""),
            )
            vehicle = Vehicle.objects.create(
                customer=customer_profile,
                plate_normalized=norm_plate,
                brand=customer_data.get("brand", "").strip() or "Chưa rõ",
                model=customer_data.get("model", "").strip() or "Chưa rõ",
                manufacture_year=int(customer_data.get("manufacture_year") or timezone.now().year),
            )
        appt = None
    else:
        raise BusinessError("Cần cung cấp lịch hẹn hoặc thông tin xe/khách hàng.", code="INVALID_INPUT")

    # Kiểm tra phiếu mở đang tồn tại
    open_order = RepairOrder.objects.filter(
        vehicle=vehicle,
        status__in=[
            RepairOrder.STATUS_RECEIVED, RepairOrder.STATUS_INSPECTING,
            RepairOrder.STATUS_WAITING_APPROVAL, RepairOrder.STATUS_REPAIRING,
            RepairOrder.STATUS_AWAITING_CHECK, RepairOrder.STATUS_READY,
        ],
    ).first()

    if open_order:
        raise BusinessError(
            f"Xe đã có phiếu mở: {open_order.code}.",
            code="ORDER_ALREADY_OPEN",
            status=409,
        )

    # Tạo phiếu
    order = RepairOrder.objects.create(
        code=RepairOrder.generate_code(),
        vehicle=vehicle,
        customer=customer_profile,
        appointment=appt,
        received_odometer=received_odometer,
        initial_condition=initial_condition,
        request=request_text,
        status=RepairOrder.STATUS_RECEIVED,
    )

    # Tạo task INSPECTION tự động
    inspection_task = WorkTask.objects.create(
        order=order,
        kind=WorkTask.KIND_INSPECTION,
        description="Kiểm tra xe đầu vào",
        status=WorkTask.STATUS_TODO,
    )

    if technician_id:
        assign_task(
            actor=actor,
            task_id=inspection_task.pk,
            technician_id=technician_id,
            reason="Phân công khi tiếp nhận xe",
        )

    log_event(
        actor=actor,
        action="VEHICLE_RECEIVED",
        order=order,
        after_state=RepairOrder.STATUS_RECEIVED,
        details={"odometer": received_odometer, "plate": vehicle.plate_normalized},
    )

    return order


@transaction.atomic
def assign_task(*, actor, task_id, technician_id, due_at=None, reason=""):
    """
    US-14: Phân công công việc cho kỹ thuật viên.
    - Kết thúc phân công cũ rồi tạo phân công mới.
    - Khóa RepairOrder → WorkTask.
    """
    from accounts.models import User

    if actor.role != "manager":
        raise BusinessError("Chỉ quản lý mới phân công.", code="FORBIDDEN", status=403)

    try:
        task = WorkTask.objects.select_related("order").select_for_update().get(pk=task_id)
    except WorkTask.DoesNotExist:
        raise BusinessError("Không tìm thấy công việc.", code="NOT_FOUND", status=404)

    try:
        technician = User.objects.get(pk=technician_id, role=User.ROLE_TECHNICIAN, is_active=True)
    except User.DoesNotExist:
        raise BusinessError("Kỹ thuật viên không tồn tại hoặc đã khóa.", code="NOT_FOUND", status=404)

    # Khóa order trước
    RepairOrder.objects.select_for_update().get(pk=task.order_id)

    # Kết thúc phân công hiện hành (nếu có)
    now = timezone.now()
    TaskAssignment.objects.filter(task=task, ended_at__isnull=True).update(ended_at=now)

    # Tạo phân công mới
    assignment = TaskAssignment.objects.create(
        task=task,
        technician=technician,
        assigned_by=actor,
        due_at=due_at,
        reason=reason,
    )

    log_event(
        actor=actor,
        action="TASK_ASSIGNED",
        order=task.order,
        details={"task_id": task_id, "technician_email": technician.email},
    )

    from django.urls import reverse
    from core.services import notify_user
    notify_user(
        recipient=technician,
        title=f"Bạn được giao công việc mới (#{task.pk})",
        message=f"Xe {task.order.vehicle.plate_normalized} (Phiếu {task.order.code}): {task.description[:60]}",
        link=reverse("workshop:task_detail", args=[task.pk]),
        icon="bi-tools",
        color="info",
    )

    return assignment


@transaction.atomic
def save_inspection_result(*, actor, task_id, symptoms, findings, recommendations, proposed_items=None):
    """
    US-11: Kỹ thuật viên ghi kết quả kiểm tra và hoàn tất.
    proposed_items: Danh sách dịch vụ và phụ tùng đề xuất (kèm trạng thái bắt buộc / tự chọn).
    """
    try:
        task = WorkTask.objects.select_related("order").select_for_update().get(
            pk=task_id, kind=WorkTask.KIND_INSPECTION
        )
    except WorkTask.DoesNotExist:
        raise BusinessError("Không tìm thấy công việc kiểm tra.", code="NOT_FOUND", status=404)

    # Kiểm tra quyền: phải là KTV đang được giao hoặc Manager
    current_assignment = TaskAssignment.objects.filter(
        task=task, ended_at__isnull=True
    ).first()
    if actor.role != "manager" and (not current_assignment or current_assignment.technician_id != actor.pk):
        raise BusinessError("Bạn không được phân công kiểm tra này.", code="FORBIDDEN", status=403)

    if task.status == WorkTask.STATUS_DONE:
        raise BusinessError("Công việc đã hoàn thành.", code="ALREADY_DONE")

    now = timezone.now()

    defaults = {
        "symptoms": symptoms,
        "findings": findings,
        "recommendations": recommendations,
        "inspected_by": actor,
        "completed_at": now,
    }
    if proposed_items is not None:
        defaults["proposed_items"] = proposed_items

    # Cập nhật hoặc tạo kết quả kiểm tra
    InspectionResult.objects.update_or_create(
        task=task,
        defaults=defaults,
    )

    # Chuyển task sang DONE
    task.status = WorkTask.STATUS_DONE
    task.completed_at = now
    task.save(update_fields=["status", "completed_at"])

    # Chuyển order sang WAITING_APPROVAL
    order = task.order
    order.status = RepairOrder.STATUS_WAITING_APPROVAL
    order.save(update_fields=["status", "updated_at"])

    log_event(
        actor=actor,
        action="INSPECTION_COMPLETED",
        order=order,
        before_state=RepairOrder.STATUS_INSPECTING,
        after_state=RepairOrder.STATUS_WAITING_APPROVAL,
        details={"task_id": task_id},
    )

    from django.urls import reverse
    from core.services import notify_managers
    notify_managers(
        title=f"Đã kiểm tra xong xe {order.vehicle.plate_normalized}",
        message=f"Phiếu {order.code} đã có kết quả kiểm tra, sẵn sàng lập báo giá.",
        link=reverse("workshop:order_detail", args=[order.pk]),
        icon="bi-clipboard2-check-fill",
        color="info",
    )

    return task


@transaction.atomic
def start_task(*, actor, task_id):
    """
    US-15: Bắt đầu công việc REPAIR hoặc INSPECTION.
    """
    try:
        task = WorkTask.objects.select_related("order").get(pk=task_id)
    except WorkTask.DoesNotExist:
        raise BusinessError("Không tìm thấy công việc.", code="NOT_FOUND", status=404)

    # Kiểm tra phân công
    current = TaskAssignment.objects.filter(task=task, ended_at__isnull=True).first()
    if not current or current.technician_id != actor.pk:
        if actor.role != "manager":
            raise BusinessError("Bạn không được phân công công việc này.", code="FORBIDDEN", status=403)

    if task.status != WorkTask.STATUS_TODO:
        raise BusinessError("Chỉ bắt đầu công việc ở trạng thái Chờ thực hiện.", code="INVALID_STATUS")

    task.status = WorkTask.STATUS_IN_PROGRESS
    task.started_at = timezone.now()
    task.save(update_fields=["status", "started_at"])

    # Cập nhật order status tương ứng nếu đang là RECEIVED hoặc WAITING_APPROVAL
    order = task.order
    if task.kind == WorkTask.KIND_INSPECTION and order.status == RepairOrder.STATUS_RECEIVED:
        order.status = RepairOrder.STATUS_INSPECTING
        order.save(update_fields=["status", "updated_at"])
    elif task.kind == WorkTask.KIND_REPAIR and order.status != RepairOrder.STATUS_REPAIRING:
        order.status = RepairOrder.STATUS_REPAIRING
        order.save(update_fields=["status", "updated_at"])

    return task


def update_progress(*, actor, task_id, result):
    """US-15 / US-17: Cập nhật tiến độ."""
    try:
        task = WorkTask.objects.get(pk=task_id)
    except WorkTask.DoesNotExist:
        raise BusinessError("Không tìm thấy công việc.", code="NOT_FOUND", status=404)

    current = TaskAssignment.objects.filter(task=task, ended_at__isnull=True).first()
    if not current or current.technician_id != actor.pk:
        if actor.role != "manager":
            raise BusinessError("Không có quyền cập nhật.", code="FORBIDDEN", status=403)

    task.result = result
    task.save(update_fields=["result"])
    return task


@transaction.atomic
def complete_task(*, actor, task_id, result=""):
    """US-15: Hoàn thành công việc REPAIR và lưu vào danh mục công việc đã thực hiện."""
    try:
        task = WorkTask.objects.select_related("order").select_for_update().get(pk=task_id)
    except WorkTask.DoesNotExist:
        raise BusinessError("Không tìm thấy công việc.", code="NOT_FOUND", status=404)

    current = TaskAssignment.objects.filter(task=task, ended_at__isnull=True).first()
    if not current or current.technician_id != actor.pk:
        if actor.role != "manager":
            raise BusinessError("Không có quyền.", code="FORBIDDEN", status=403)

    if task.status == WorkTask.STATUS_DONE:
        raise BusinessError("Công việc này đã ở trạng thái hoàn thành.", code="ALREADY_DONE")

    now = timezone.now()
    before_status = task.status
    if not task.started_at:
        task.started_at = now
    task.status = WorkTask.STATUS_DONE
    cleaned_result = (result or "").strip()
    task.result = cleaned_result or task.result or "Đã hoàn thành thực hiện."
    task.completed_at = now
    task.save(update_fields=["status", "result", "started_at", "completed_at"])

    log_event(
        actor=actor,
        action="TASK_COMPLETED",
        order=task.order,
        before_state=before_status,
        after_state=WorkTask.STATUS_DONE,
        details={"task_id": task.pk, "description": task.description},
    )

    # Tự động xuất kho phụ tùng nếu công việc gắn với dòng báo giá phụ tùng (PART)
    if task.kind == WorkTask.KIND_REPAIR and task.quote_line_id:
        from catalog.services import deduct_stock_for_task
        deduct_stock_for_task(actor=actor, task=task)

    # Kiểm tra xem toàn bộ các task REPAIR của order đã xong chưa
    order = task.order
    repair_tasks = order.tasks.filter(kind=WorkTask.KIND_REPAIR)
    if repair_tasks.exists() and not repair_tasks.exclude(status=WorkTask.STATUS_DONE).exists():
        # Kiểm tra không có báo giá phát sinh nào đang PENDING
        has_pending_quote = order.quotations.filter(status="PENDING").exists()
        if not has_pending_quote:
            order.status = RepairOrder.STATUS_AWAITING_CHECK
            order.save(update_fields=["status", "updated_at"])
            from django.urls import reverse
            from core.services import notify_managers
            notify_managers(
                title=f"Phiếu {order.code} hoàn tất sửa chữa",
                message=f"Xe {order.vehicle.plate_normalized} đã xong các hạng mục, chờ nghiệm thu cuối.",
                link=reverse("workshop:order_detail", args=[order.pk]),
                icon="bi-check2-all",
                color="success",
            )

    return task


@transaction.atomic
def complete_tasks_bulk(*, actor, task_ids, result=""):
    """Hoàn thành hàng loạt nhiều công việc REPAIR mà KTV (hoặc Quản lý) đã tích chọn."""
    clean_ids = []
    for raw_id in task_ids or []:
        try:
            tid = int(raw_id)
            if tid not in clean_ids:
                clean_ids.append(tid)
        except (TypeError, ValueError):
            continue

    if not clean_ids:
        raise BusinessError("Vui lòng tích chọn ít nhất một công việc sửa chữa để hoàn thành.", code="EMPTY_SELECTION")

    tasks_map = {
        t.pk: t
        for t in WorkTask.objects.select_related("order").filter(pk__in=clean_ids)
    }

    completed = []
    for tid in clean_ids:
        task = tasks_map.get(tid)
        if not task:
            raise BusinessError(f"Không tìm thấy công việc #{tid}.", code="NOT_FOUND", status=404)
        if task.kind != WorkTask.KIND_REPAIR:
            raise BusinessError(
                f"Công việc #{tid} ({task.description}) là việc Kiểm tra, vui lòng dùng chức năng Ghi kết quả kiểm tra.",
                code="INVALID_KIND",
            )
        if task.status in (WorkTask.STATUS_DONE, WorkTask.STATUS_CANCELLED):
            continue
        completed.append(complete_task(actor=actor, task_id=tid, result=result))

    if not completed:
        raise BusinessError("Các công việc đã chọn đều đã hoàn thành hoặc đã hủy.", code="NOTHING_TO_COMPLETE")

    return completed


@transaction.atomic
def cancel_order(*, actor, order_id, cancel_reason):
    """
    US-23: Hủy phiếu trước sửa chữa (hỗ trợ xử lý hoàn cọc tự động nếu khách đã đặt cọc).
    - Quản lý có thể hủy khi chưa bắt đầu REPAIR và chưa có khoản thu quyết toán (SETTLEMENT).
    - Nếu phiếu có khoản đặt cọc (DEPOSIT), tự động chuyển sang trạng thái REFUNDED (Đã hoàn cọc).
    - cancel_reason bắt buộc.
    - Đóng các task đang mở (status=CANCELLED).
    - Hủy các báo giá DRAFT/PENDING (chuyển sang SUPERSEDED).
    - Chuyển RepairOrder.status sang CANCELLED.
    - Ghi AuditEvent và gửi thông báo/Email cho khách.
    """
    from django.urls import reverse
    from core.services import notify_user
    from payments.models import Payment
    from payments.services import refund_order_deposits

    if actor.role != "manager":
        raise BusinessError("Chỉ quản lý mới có thể hủy phiếu.", code="FORBIDDEN", status=403)

    if not cancel_reason or not cancel_reason.strip():
        raise BusinessError("Lý do hủy là bắt buộc.", code="REASON_REQUIRED")

    try:
        order = RepairOrder.objects.select_for_update().select_related("customer__user", "vehicle").get(pk=order_id)
    except RepairOrder.DoesNotExist:
        raise BusinessError("Không tìm thấy phiếu sửa chữa.", code="NOT_FOUND", status=404)

    # Kiểm tra trạng thái phù hợp để hủy
    if order.status in (RepairOrder.STATUS_DELIVERED, RepairOrder.STATUS_CANCELLED):
        raise BusinessError(f"Không thể hủy phiếu ở trạng thái {order.get_status_display()}.", code="INVALID_STATUS")

    # Kiểm tra chưa có công việc REPAIR nào bắt đầu
    started_repairs = order.tasks.filter(
        kind=WorkTask.KIND_REPAIR,
        status__in=[WorkTask.STATUS_IN_PROGRESS, WorkTask.STATUS_DONE],
    ).exists()
    if started_repairs or order.status in (RepairOrder.STATUS_AWAITING_CHECK, RepairOrder.STATUS_READY):
        raise BusinessError("Công việc sửa chữa đã bắt đầu, không thể hủy tự động.", code="REPAIR_STARTED", status=409)

    # Chỉ chặn nếu đã phát sinh khoản thu quyết toán (SETTLEMENT)
    has_settlement = order.payments.filter(
        payment_type=Payment.TYPE_SETTLEMENT,
        status=Payment.STATUS_CONFIRMED,
    ).exists()
    if has_settlement:
        raise BusinessError("Phiếu đã phát sinh khoản thu quyết toán, không thể hủy tự động.", code="HAS_PAYMENTS", status=409)

    # Xử lý hoàn cọc (nếu khách đã đặt cọc trước)
    refunded_amount = refund_order_deposits(
        actor=actor,
        order=order,
        reason=cancel_reason.strip(),
    )

    # Đóng các task đang mở
    order.tasks.exclude(status=WorkTask.STATUS_DONE).update(status=WorkTask.STATUS_CANCELLED)

    # Hủy các báo giá chưa quyết định hoặc đã duyệt nhưng chưa sửa
    order.quotations.filter(status__in=["DRAFT", "PENDING", "ACCEPTED"]).update(status="SUPERSEDED")

    before_state = order.status
    order.status = RepairOrder.STATUS_CANCELLED
    order.cancel_reason = cancel_reason.strip()
    order.save(update_fields=["status", "cancel_reason", "updated_at"])

    log_event(
        actor=actor,
        action="ORDER_CANCELLED",
        order=order,
        before_state=before_state,
        after_state=RepairOrder.STATUS_CANCELLED,
        details={
            "reason": cancel_reason.strip(),
            "refunded_deposit": str(refunded_amount),
        },
    )

    if order.customer and order.customer.user:
        refund_msg = (
            f" Khoản tiền đặt cọc {refunded_amount:,.0f} ₫ của bạn đã được xử lý hoàn cọc."
            if refunded_amount > 0 else ""
        )
        notify_user(
            recipient=order.customer.user,
            title=f"Phiếu sửa chữa {order.code} đã hủy" + (" & Hoàn cọc" if refunded_amount > 0 else ""),
            message=(
                f"Phiếu sửa chữa {order.code} (xe {order.vehicle.plate_normalized}) đã được hủy. "
                f"Lý do: {cancel_reason.strip()}.{refund_msg}"
            ),
            link=reverse("workshop:order_detail", args=[order.pk]),
            icon="bi-arrow-counterclockwise" if refunded_amount > 0 else "bi-x-circle-fill",
            color="warning",
            send_email=True,
        )

    return order


@transaction.atomic
def record_completion_check(*, actor, order_id, result, notes):
    """
    US-18: Kiểm tra hoàn tất sửa chữa (Manager).
    - result: PASS hoặc FAIL.
    - PASS: chỉ khi tất cả REPAIR tasks đều DONE và không có báo giá PENDING -> chuyển READY.
    - FAIL: ghi chú lỗi cần khắc phục, order giữ REPAIRING.
    """
    from .models import CompletionCheck

    if actor.role != "manager":
        raise BusinessError("Chỉ quản lý mới thực hiện kiểm tra cuối.", code="FORBIDDEN", status=403)

    if result not in (CompletionCheck.RESULT_PASS, CompletionCheck.RESULT_FAIL):
        raise BusinessError("Kết quả kiểm tra không hợp lệ.", code="INVALID_RESULT")

    try:
        order = RepairOrder.objects.select_for_update().get(pk=order_id)
    except RepairOrder.DoesNotExist:
        raise BusinessError("Không tìm thấy phiếu sửa chữa.", code="NOT_FOUND", status=404)

    # Phải có ít nhất 1 task REPAIR và tất cả phải DONE
    repair_tasks = order.tasks.filter(kind=WorkTask.KIND_REPAIR)
    if not repair_tasks.exists():
        raise BusinessError("Phiếu chưa có công việc sửa chữa nào.", code="NO_REPAIR_TASKS")

    open_tasks = repair_tasks.exclude(status=WorkTask.STATUS_DONE)
    if open_tasks.exists():
        raise BusinessError("Còn công việc sửa chữa chưa hoàn thành.", code="TASKS_NOT_DONE")

    # Không được có báo giá PENDING
    if order.quotations.filter(status="PENDING").exists():
        raise BusinessError("Còn báo giá đang chờ khách duyệt.", code="PENDING_QUOTATION")

    check = CompletionCheck.objects.create(
        order=order,
        checked_by=actor,
        result=result,
        notes=notes or "",
    )

    if result == CompletionCheck.RESULT_PASS:
        order.status = RepairOrder.STATUS_READY
        order.save(update_fields=["status", "updated_at"])
    else:
        order.status = RepairOrder.STATUS_REPAIRING
        order.save(update_fields=["status", "updated_at"])

    log_event(
        actor=actor,
        action="COMPLETION_CHECK_RECORDED",
        order=order,
        details={"result": result, "notes": notes},
    )

    return check

