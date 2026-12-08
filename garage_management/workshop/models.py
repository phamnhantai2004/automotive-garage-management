import uuid

from django.conf import settings
from django.db import models

from customers.models import CustomerProfile, Vehicle


class RepairOrder(models.Model):
    """Hồ sơ trung tâm của một lần tiếp nhận và dịch vụ."""

    STATUS_RECEIVED = "RECEIVED"
    STATUS_INSPECTING = "INSPECTING"
    STATUS_WAITING_APPROVAL = "WAITING_APPROVAL"
    STATUS_REPAIRING = "REPAIRING"
    STATUS_AWAITING_CHECK = "AWAITING_CHECK"
    STATUS_READY = "READY"
    STATUS_DELIVERED = "DELIVERED"
    STATUS_CANCELLED = "CANCELLED"
    STATUS_CHOICES = [
        (STATUS_RECEIVED, "Đã tiếp nhận"),
        (STATUS_INSPECTING, "Đang kiểm tra"),
        (STATUS_WAITING_APPROVAL, "Chờ duyệt báo giá"),
        (STATUS_REPAIRING, "Đang sửa chữa"),
        (STATUS_AWAITING_CHECK, "Chờ kiểm tra cuối"),
        (STATUS_READY, "Sẵn sàng giao"),
        (STATUS_DELIVERED, "Đã giao"),
        (STATUS_CANCELLED, "Đã hủy"),
    ]

    code = models.CharField("Mã phiếu", max_length=30, unique=True)
    vehicle = models.ForeignKey(
        Vehicle, on_delete=models.PROTECT,
        related_name="repair_orders", verbose_name="Xe",
    )
    customer = models.ForeignKey(
        CustomerProfile, on_delete=models.PROTECT,
        related_name="repair_orders", verbose_name="Khách hàng",
    )
    appointment = models.OneToOneField(
        "appointments.Appointment", on_delete=models.PROTECT,
        null=True, blank=True,
        related_name="repair_order", verbose_name="Lịch hẹn",
    )
    received_odometer = models.PositiveIntegerField("Số km lúc nhận")
    initial_condition = models.TextField("Tình trạng ban đầu")
    request = models.TextField("Yêu cầu khách hàng")
    status = models.CharField(
        "Trạng thái", max_length=32,
        choices=STATUS_CHOICES, default=STATUS_RECEIVED,
    )
    cancel_reason = models.TextField("Lý do hủy", default="", blank=True)
    received_at = models.DateTimeField("Ngày tiếp nhận", auto_now_add=True)
    updated_at = models.DateTimeField("Cập nhật", auto_now=True)

    class Meta:
        db_table = "repair_order"
        indexes = [
            models.Index(
                fields=["vehicle", "status"],
                name="ix_order_vehicle_status",
            ),
            models.Index(
                fields=["customer", "received_at"],
                name="ix_order_customer_received",
            ),
        ]
        verbose_name = "Phiếu sửa chữa"
        verbose_name_plural = "Phiếu sửa chữa"

    def __str__(self):
        return f"Phiếu {self.code} - {self.vehicle.plate_normalized} ({self.status})"

    @staticmethod
    def generate_code():
        """Generate unique order code based on UUID to avoid collisions."""
        return f"RO-{uuid.uuid4().hex[:8].upper()}"

    def is_open(self):
        return self.status not in (self.STATUS_DELIVERED, self.STATUS_CANCELLED)

    @property
    def current_technicians(self):
        """Danh sách các KTV đang được phân công xử lý các công việc trong phiếu."""
        from accounts.models import User
        tech_ids = TaskAssignment.objects.filter(
            task__order=self, ended_at__isnull=True
        ).values_list("technician_id", flat=True).distinct()
        return User.objects.filter(id__in=tech_ids)


class WorkTask(models.Model):
    """Một công việc kiểm tra hoặc một dòng sửa chữa được duyệt."""

    KIND_INSPECTION = "INSPECTION"
    KIND_REPAIR = "REPAIR"
    KIND_CHOICES = [
        (KIND_INSPECTION, "Kiểm tra"),
        (KIND_REPAIR, "Sửa chữa"),
    ]

    STATUS_TODO = "TODO"
    STATUS_IN_PROGRESS = "IN_PROGRESS"
    STATUS_DONE = "DONE"
    STATUS_CANCELLED = "CANCELLED"
    STATUS_CHOICES = [
        (STATUS_TODO, "Chờ thực hiện"),
        (STATUS_IN_PROGRESS, "Đang thực hiện"),
        (STATUS_DONE, "Hoàn tất"),
        (STATUS_CANCELLED, "Đã hủy"),
    ]

    order = models.ForeignKey(
        RepairOrder, on_delete=models.PROTECT,
        related_name="tasks", verbose_name="Phiếu sửa chữa",
    )
    kind = models.CharField("Loại", max_length=16, choices=KIND_CHOICES)
    quote_line = models.OneToOneField(
        "quotations.QuotationLine", on_delete=models.PROTECT,
        null=True, blank=True,
        related_name="work_task", verbose_name="Dòng báo giá",
    )
    description = models.TextField("Mô tả công việc")
    status = models.CharField(
        "Trạng thái", max_length=32,
        choices=STATUS_CHOICES, default=STATUS_TODO,
    )
    result = models.TextField("Kết quả", default="", blank=True)
    started_at = models.DateTimeField("Bắt đầu", null=True, blank=True)
    completed_at = models.DateTimeField("Hoàn tất", null=True, blank=True)

    class Meta:
        db_table = "work_task"
        indexes = [
            models.Index(
                fields=["order", "status"],
                name="ix_task_order_status",
            ),
        ]
        verbose_name = "Công việc"
        verbose_name_plural = "Công việc"

    def __str__(self):
        return f"Task #{self.pk} [{self.kind}] - {self.status}"

    @property
    def current_assignment(self):
        """Phân công hiện hành (ended_at is None)."""
        return self.assignments.filter(ended_at__isnull=True).select_related("technician").first()


class TaskAssignment(models.Model):
    """Bảng liên kết giữa công việc và kỹ thuật viên theo thời gian."""

    task = models.ForeignKey(
        WorkTask, on_delete=models.PROTECT,
        related_name="assignments", verbose_name="Công việc",
    )
    technician = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="task_assignments", verbose_name="Kỹ thuật viên",
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="assigned_tasks", verbose_name="Người phân công",
    )
    assigned_at = models.DateTimeField("Ngày phân công", auto_now_add=True)
    ended_at = models.DateTimeField("Kết thúc", null=True, blank=True)
    due_at = models.DateTimeField("Hạn dự kiến", null=True, blank=True)
    reason = models.TextField("Lý do chuyển", default="", blank=True)

    class Meta:
        db_table = "task_assignment"
        indexes = [
            models.Index(
                fields=["task", "ended_at"],
                name="ix_assign_task_ended",
            ),
            models.Index(
                fields=["technician", "ended_at"],
                name="ix_assign_tech_ended",
            ),
        ]
        verbose_name = "Phân công"
        verbose_name_plural = "Phân công"

    def __str__(self):
        return f"Assign #{self.pk} - Task #{self.task_id} → {self.technician}"

    @property
    def is_current(self):
        return self.ended_at is None


class InspectionResult(models.Model):
    """Kết quả kiểm tra đầu vào của xe."""

    task = models.OneToOneField(
        WorkTask, on_delete=models.PROTECT,
        related_name="inspection_result", verbose_name="Công việc kiểm tra",
    )
    symptoms = models.TextField("Triệu chứng")
    findings = models.TextField("Phát hiện")
    recommendations = models.TextField("Đề xuất")
    proposed_items = models.JSONField(
        "Hạng mục đề xuất",
        default=list,
        blank=True,
        help_text="Danh sách dịch vụ và phụ tùng KTV đề xuất kèm trạng thái bắt buộc/tự chọn.",
    )
    inspected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="inspections", verbose_name="Người kiểm tra",
    )
    completed_at = models.DateTimeField("Hoàn tất", null=True, blank=True)

    class Meta:
        db_table = "inspection_result"
        verbose_name = "Kết quả kiểm tra"
        verbose_name_plural = "Kết quả kiểm tra"

    def __str__(self):
        return f"Inspection for Task #{self.task_id}"


class CompletionCheck(models.Model):
    """Ghi nhận từng lần kiểm tra trước bàn giao."""

    RESULT_PASS = "PASS"
    RESULT_FAIL = "FAIL"
    RESULT_CHOICES = [
        (RESULT_PASS, "Đạt"),
        (RESULT_FAIL, "Không đạt"),
    ]

    order = models.ForeignKey(
        RepairOrder, on_delete=models.PROTECT,
        related_name="completion_checks", verbose_name="Phiếu sửa chữa",
    )
    checked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="completion_checks", verbose_name="Người kiểm tra",
    )
    result = models.CharField("Kết quả", max_length=16, choices=RESULT_CHOICES)
    notes = models.TextField("Ghi chú")
    checked_at = models.DateTimeField("Thời điểm kiểm tra", auto_now_add=True)

    class Meta:
        db_table = "completion_check"
        indexes = [
            models.Index(
                fields=["order", "checked_at"],
                name="ix_check_order_time",
            ),
        ]
        verbose_name = "Kiểm tra cuối"
        verbose_name_plural = "Kiểm tra cuối"

    def __str__(self):
        return f"Check #{self.pk} - {self.result}"


class Handover(models.Model):
    """Biên nhận bàn giao duy nhất của một phiếu."""

    order = models.OneToOneField(
        RepairOrder, on_delete=models.PROTECT,
        related_name="handover", verbose_name="Phiếu sửa chữa",
    )
    delivered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="handovers", verbose_name="Người giao",
    )
    recipient_name = models.CharField("Người nhận", max_length=100)
    notes = models.TextField("Ghi chú", default="", blank=True)
    delivered_at = models.DateTimeField("Thời điểm bàn giao", auto_now_add=True)

    class Meta:
        db_table = "handover"
        indexes = [
            models.Index(
                fields=["delivered_at"],
                name="ix_handover_time",
            ),
        ]
        verbose_name = "Bàn giao"
        verbose_name_plural = "Bàn giao"

    def __str__(self):
        return f"Handover #{self.pk} - Order {self.order.code}"
