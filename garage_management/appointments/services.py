"""
appointments/services.py – Business logic cho lịch hẹn.
Thứ tự khóa: Vehicle → AppointmentSlot → Appointment.
"""

from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from audit.services import log_event
from garage_management.api_utils import BusinessError

from .models import Appointment, AppointmentSlot

DEFAULT_SLOT_HOURS = (8, 9, 10, 11, 13, 14, 15, 16)


def ensure_upcoming_slots(days=7, default_capacity=3):
    """
    Đảm bảo hệ thống luôn có sẵn khung giờ tiếp nhận cho `days` ngày tới
    (Sáng: 08:00–12:00, Chiều: 13:00–17:00, mỗi khung 1 giờ).
    Idempotent và an toàn khi nhiều request gọi đồng thời.
    """
    now_local = timezone.localtime(timezone.now())
    last_target_date = (now_local + timedelta(days=days - 1)).date()

    # Nếu đã có khung giờ mở cho ngày cuối trong cửa sổ thì bỏ qua nhanh
    if AppointmentSlot.objects.filter(
        start_at__date__gte=last_target_date,
        start_at__gt=now_local,
    ).exists():
        return 0

    existing_starts = set(
        AppointmentSlot.objects.filter(start_at__gt=now_local).values_list("start_at", flat=True)
    )
    to_create = []
    for day_offset in range(days):
        base_day = now_local + timedelta(days=day_offset)
        for hour in DEFAULT_SLOT_HOURS:
            start_dt = base_day.replace(hour=hour, minute=0, second=0, microsecond=0)
            if start_dt <= now_local or start_dt in existing_starts:
                continue
            to_create.append(
                AppointmentSlot(
                    start_at=start_dt,
                    end_at=start_dt + timedelta(hours=1),
                    capacity=default_capacity,
                    is_open=True,
                )
            )

    if to_create:
        AppointmentSlot.objects.bulk_create(to_create, ignore_conflicts=True)
    return len(to_create)


@transaction.atomic
def book_appointment(*, actor, vehicle, slot_id, need):
    """
    US-07: Khách đặt lịch hẹn.
    - Kiểm tra chủ xe, xe hoạt động, giờ tương lai.
    - Khóa Vehicle rồi Slot trước kiểm tra lịch trùng.
    - Tạo Appointment PENDING (chưa chiếm chỗ CONFIRMED).
    """
    from customers.models import Vehicle

    # Kiểm tra phạm vi quyền
    if actor.role == "customer":
        if not hasattr(actor, "customer_profile") or vehicle.customer_id != actor.customer_profile.id:
            raise BusinessError("Bạn không phải chủ xe này.", code="FORBIDDEN", status=403)

    if not vehicle.is_active:
        raise BusinessError("Xe đã ngừng sử dụng.", code="VEHICLE_INACTIVE")

    # Lấy slot và khóa
    try:
        slot = AppointmentSlot.objects.select_for_update().get(pk=slot_id)
    except AppointmentSlot.DoesNotExist:
        raise BusinessError("Khung giờ không tồn tại.", code="NOT_FOUND", status=404)

    if slot.start_at <= timezone.now():
        raise BusinessError("Khung giờ đã qua.", code="SLOT_PAST")

    if not slot.is_open:
        raise BusinessError("Khung giờ này không còn nhận lịch.", code="SLOT_CLOSED")

    # Khóa vehicle để kiểm tra lịch trùng và trạng thái xe tại xưởng
    from workshop.models import RepairOrder
    vehicle = Vehicle.objects.select_for_update().get(pk=vehicle.pk)

    # Chặn đặt lịch nếu xe đang sửa chữa tại gara (có phiếu mở chưa bàn giao)
    open_order = (
        RepairOrder.objects
        .filter(vehicle=vehicle)
        .exclude(status__in=[RepairOrder.STATUS_DELIVERED, RepairOrder.STATUS_CANCELLED])
        .first()
    )
    if open_order:
        raise BusinessError(
            f"Xe {vehicle.plate_normalized} hiện đang sửa tại gara (Phiếu {open_order.code} – {open_order.get_status_display()}). "
            "Không thể chọn đặt dịch vụ sửa xe mới cho đến khi xe được bàn giao.",
            code="VEHICLE_IN_WORKSHOP",
        )

    # Kiểm tra cùng xe đã có lịch PENDING/CONFIRMED ở slot này
    existing = Appointment.objects.filter(
        vehicle=vehicle,
        slot=slot,
        status__in=[Appointment.STATUS_PENDING, Appointment.STATUS_CONFIRMED],
    ).exists()
    if existing:
        raise BusinessError(
            "Xe này đã có lịch hẹn ở khung giờ được chọn.",
            code="DUPLICATE_APPOINTMENT",
        )

    appointment = Appointment.objects.create(
        vehicle=vehicle,
        slot=slot,
        need=need,
        status=Appointment.STATUS_PENDING,
        created_by=actor,
    )

    log_event(
        actor=actor,
        action="APPOINTMENT_BOOKED",
        appointment=appointment,
        after_state=Appointment.STATUS_PENDING,
        details={"slot_id": slot.pk, "vehicle_plate": vehicle.plate_normalized},
    )

    from django.urls import reverse
    from core.services import notify_managers
    notify_managers(
        title=f"Lịch hẹn mới #{appointment.pk} – {vehicle.plate_normalized}",
        message=f"Khách {vehicle.customer.full_name} đặt lịch: {need[:60]}",
        link=reverse("appointments:appointment_detail", args=[appointment.pk]),
        icon="bi-calendar2-plus-fill",
        color="warning",
    )

    return appointment


@transaction.atomic
def confirm_appointment(*, actor, appointment_id):
    """
    US-08: Manager xác nhận lịch hẹn.
    Khóa Vehicle → Slot → Appointment; đếm CONFIRMED+RECEIVED rồi xác nhận.
    """
    if actor.role != "manager":
        raise BusinessError("Chỉ quản lý mới có thể xác nhận.", code="FORBIDDEN", status=403)

    try:
        appt = Appointment.objects.select_related("vehicle", "slot").get(pk=appointment_id)
    except Appointment.DoesNotExist:
        raise BusinessError("Không tìm thấy lịch hẹn.", code="NOT_FOUND", status=404)

    if appt.status != Appointment.STATUS_PENDING:
        raise BusinessError("Chỉ xác nhận lịch ở trạng thái Chờ xác nhận.", code="INVALID_STATUS")

    # Khóa theo thứ tự Vehicle → Slot → Appointment
    from customers.models import Vehicle
    vehicle = Vehicle.objects.select_for_update().get(pk=appt.vehicle_id)
    slot = AppointmentSlot.objects.select_for_update().get(pk=appt.slot_id)
    appt = Appointment.objects.select_for_update().get(pk=appointment_id)

    # Đếm CONFIRMED + RECEIVED
    confirmed_count = Appointment.objects.filter(
        slot=slot,
        status__in=[Appointment.STATUS_CONFIRMED, Appointment.STATUS_RECEIVED],
    ).count()

    if confirmed_count >= slot.capacity:
        raise BusinessError(
            f"Khung giờ đã đủ sức chứa ({slot.capacity}).",
            code="SLOT_FULL",
            status=409,
        )

    appt.status = Appointment.STATUS_CONFIRMED
    appt.save(update_fields=["status", "updated_at"])

    log_event(
        actor=actor,
        action="APPOINTMENT_CONFIRMED",
        appointment=appt,
        before_state=Appointment.STATUS_PENDING,
        after_state=Appointment.STATUS_CONFIRMED,
    )

    if appt.vehicle.customer.user_id:
        from django.urls import reverse
        from core.services import notify_user
        notify_user(
            recipient=appt.vehicle.customer.user,
            title=f"Lịch hẹn #{appt.pk} đã được xác nhận",
            message=f"Xe {appt.vehicle.plate_normalized} đã được gara duyệt lịch tiếp nhận.",
            link=reverse("appointments:appointment_detail", args=[appt.pk]),
            icon="bi-calendar2-check-fill",
            color="success",
        )

    return appt


@transaction.atomic
def cancel_appointment(*, actor, appointment_id, reason):
    """
    US-09: Hủy lịch hẹn.
    - Khách: chỉ hủy lịch của chính mình, trước giờ hẹn.
    - Manager: theo quy tắc, reason bắt buộc.
    - Lịch đã RECEIVED không hủy được.
    """
    if not reason or not reason.strip():
        raise BusinessError("Lý do hủy là bắt buộc.", code="REASON_REQUIRED")

    try:
        appt = Appointment.objects.select_related("vehicle", "slot").get(pk=appointment_id)
    except Appointment.DoesNotExist:
        raise BusinessError("Không tìm thấy lịch hẹn.", code="NOT_FOUND", status=404)

    if appt.status == Appointment.STATUS_RECEIVED:
        raise BusinessError("Không thể hủy lịch đã tiếp nhận.", code="ALREADY_RECEIVED")

    if appt.status in (Appointment.STATUS_CANCELLED, Appointment.STATUS_NO_SHOW):
        raise BusinessError("Lịch hẹn đã kết thúc.", code="INVALID_STATUS")

    if actor.role == "customer":
        if not hasattr(actor, "customer_profile") or appt.vehicle.customer_id != actor.customer_profile.id:
            raise BusinessError("Bạn không có quyền hủy lịch này.", code="FORBIDDEN", status=403)
        if appt.slot.start_at <= timezone.now():
            raise BusinessError("Không thể hủy lịch sau giờ hẹn.", code="TOO_LATE")

    appt.status = Appointment.STATUS_CANCELLED
    appt.cancel_reason = reason.strip()
    appt.save(update_fields=["status", "cancel_reason", "updated_at"])

    log_event(
        actor=actor,
        action="APPOINTMENT_CANCELLED",
        appointment=appt,
        before_state=Appointment.STATUS_CONFIRMED,
        after_state=Appointment.STATUS_CANCELLED,
        details={"reason": reason},
    )

    return appt


@transaction.atomic
def mark_no_show(*, actor, appointment_id):
    """
    US-08: Manager đánh dấu không đến - chỉ sau giờ hẹn, chưa tiếp nhận.
    """
    if actor.role != "manager":
        raise BusinessError("Chỉ quản lý mới có thể đánh dấu.", code="FORBIDDEN", status=403)

    try:
        appt = Appointment.objects.get(pk=appointment_id)
    except Appointment.DoesNotExist:
        raise BusinessError("Không tìm thấy lịch hẹn.", code="NOT_FOUND", status=404)

    if appt.status != Appointment.STATUS_CONFIRMED:
        raise BusinessError("Chỉ đánh dấu không đến cho lịch đã xác nhận.", code="INVALID_STATUS")

    if appt.slot.start_at > timezone.now():
        raise BusinessError("Chưa đến giờ hẹn.", code="TOO_EARLY")

    appt.status = Appointment.STATUS_NO_SHOW
    appt.save(update_fields=["status", "updated_at"])

    log_event(
        actor=actor,
        action="APPOINTMENT_NO_SHOW",
        appointment=appt,
        before_state=Appointment.STATUS_CONFIRMED,
        after_state=Appointment.STATUS_NO_SHOW,
    )

    return appt
