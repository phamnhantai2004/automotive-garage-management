"""
Audit service – ghi nhật ký nghiệp vụ trong cùng transaction.
"""

from audit.models import AuditEvent


def log_event(*, actor, action, appointment=None, order=None,
              before_state="", after_state="", details=None):
    """
    Tạo AuditEvent trong transaction hiện tại.
    - Phải có đúng một trong appointment hoặc order.
    - actor là request.user, không nhận từ dữ liệu client.
    """
    if details is None:
        details = {}

    # XOR validation
    has_appt = appointment is not None
    has_order = order is not None
    if has_appt == has_order:
        raise ValueError("log_event cần đúng một trong appointment hoặc order.")

    return AuditEvent.objects.create(
        actor=actor,
        action=action,
        appointment=appointment,
        order=order,
        before_state=str(before_state),
        after_state=str(after_state),
        details=details,
    )
