"""
workshop/selectors.py – Truy vấn chỉ đọc cho phiếu và công việc.
"""

from .models import RepairOrder, TaskAssignment, WorkTask


def get_tasks_for_technician(technician):
    """Trả về công việc đang được giao cho kỹ thuật viên."""
    current_assignments = TaskAssignment.objects.filter(
        technician=technician,
        ended_at__isnull=True,
    ).values_list("task_id", flat=True)

    return WorkTask.objects.filter(
        pk__in=current_assignments,
        status__in=[WorkTask.STATUS_TODO, WorkTask.STATUS_IN_PROGRESS],
    ).select_related("order__vehicle").order_by("-order__received_at")


def get_open_orders():
    """Trả về các phiếu đang mở (chưa giao hoặc hủy)."""
    return RepairOrder.objects.exclude(
        status__in=[RepairOrder.STATUS_DELIVERED, RepairOrder.STATUS_CANCELLED]
    ).select_related("vehicle", "customer").order_by("-received_at")


def get_order_by_id(order_id):
    """Lấy phiếu theo ID."""
    try:
        return RepairOrder.objects.select_related("vehicle", "customer", "appointment").get(pk=order_id)
    except RepairOrder.DoesNotExist:
        return None
