"""
catalog/services.py – Nghiệp vụ quản lý kho phụ tùng, tự động xuất kho khi sửa chữa và cảnh báo tồn kho thấp.
"""

from django.db import transaction
from django.urls import reverse

from core.services import notify_managers
from garage_management.api_utils import BusinessError

from .models import CatalogItem, StockMovement


def _trigger_low_stock_alert_if_needed(item):
    """Nếu phụ tùng chạm hoặc dưới ngưỡng tồn kho thấp, gửi cảnh báo cho Quản lý."""
    if item.is_low_stock:
        status_label = "HẾT HÀNG (0)" if item.stock_quantity == 0 else f"chỉ còn {item.stock_quantity} {item.unit}"
        notify_managers(
            title=f"Cảnh báo tồn kho thấp: [{item.code}] {item.name}",
            message=(
                f"Phụ tùng [{item.code}] {item.name} hiện {status_label} "
                f"(ngưỡng cảnh báo: {item.low_stock_threshold} {item.unit}). Vui lòng nhập thêm hàng!"
            ),
            link=f"{reverse('catalog:catalog_list')}?kind=PART",
            icon="bi-box-seam-fill",
            color="danger" if item.stock_quantity == 0 else "warning",
            send_email=True,
        )


@transaction.atomic
def adjust_part_stock(*, actor, item_id, movement_type, quantity, note="", order=None):
    """
    Quản lý thực hiện Nhập kho (IN), Xuất kho (OUT) hoặc Kiểm kê đặt lại tồn kho (ADJUST).
    """
    if actor.role != "manager" and not getattr(actor, "is_superuser", False):
        raise BusinessError("Chỉ quản lý mới có quyền điều chỉnh tồn kho phụ tùng.", code="FORBIDDEN", status=403)

    try:
        item = CatalogItem.objects.select_for_update().get(pk=item_id)
    except CatalogItem.DoesNotExist:
        raise BusinessError("Không tìm thấy phụ tùng.", code="NOT_FOUND", status=404)

    if item.kind != CatalogItem.KIND_PART:
        raise BusinessError("Chỉ áp dụng quản lý tồn kho cho Phụ tùng (PART).", code="INVALID_KIND")

    qty = int(quantity)
    if movement_type == StockMovement.MOVE_IN:
        if qty <= 0:
            raise BusinessError("Số lượng nhập kho phải lớn hơn 0.", code="INVALID_QUANTITY")
        delta = qty
        new_stock = item.stock_quantity + qty
    elif movement_type == StockMovement.MOVE_OUT:
        if qty <= 0:
            raise BusinessError("Số lượng xuất kho phải lớn hơn 0.", code="INVALID_QUANTITY")
        if qty > item.stock_quantity:
            raise BusinessError(
                f"Số lượng xuất ({qty}) vượt quá tồn kho hiện tại ({item.stock_quantity} {item.unit}).",
                code="INSUFFICIENT_STOCK",
            )
        delta = -qty
        new_stock = item.stock_quantity - qty
    elif movement_type == StockMovement.MOVE_ADJUST:
        if qty < 0:
            raise BusinessError("Số lượng tồn kho kiểm kê không được âm.", code="INVALID_QUANTITY")
        delta = qty - item.stock_quantity
        new_stock = qty
    else:
        raise BusinessError("Loại giao dịch kho không hợp lệ.", code="INVALID_MOVEMENT_TYPE")

    item.stock_quantity = new_stock
    item.save(update_fields=["stock_quantity"])

    movement = StockMovement.objects.create(
        item=item,
        movement_type=movement_type,
        quantity=delta,
        stock_after=new_stock,
        order=order,
        note=(note or "").strip() or f"{dict(StockMovement.MOVE_CHOICES).get(movement_type)} [{item.code}]",
        actor=actor,
    )

    _trigger_low_stock_alert_if_needed(item)
    return movement


@transaction.atomic
def deduct_stock_for_task(*, actor, task):
    """
    Tự động trừ tồn kho phụ tùng khi Kỹ thuật viên hoàn tất công việc gắn với dòng báo giá PART.
    """
    if not task.quote_line_id:
        return None

    quote_line = task.quote_line
    if not quote_line or not quote_line.catalog_item_id:
        return None

    item = CatalogItem.objects.select_for_update().filter(pk=quote_line.catalog_item_id).first()
    if not item or item.kind != CatalogItem.KIND_PART:
        return None

    qty = max(int(quote_line.quantity or 1), 1)
    actual_deduct = min(item.stock_quantity, qty)
    new_stock = max(item.stock_quantity - qty, 0)

    item.stock_quantity = new_stock
    item.save(update_fields=["stock_quantity"])

    movement = StockMovement.objects.create(
        item=item,
        movement_type=StockMovement.MOVE_OUT,
        quantity=-actual_deduct,
        stock_after=new_stock,
        order=task.order,
        note=f"Xuất kho tự động cho Phiếu {task.order.code} (Xe {task.order.vehicle.plate_normalized})",
        actor=actor,
    )

    _trigger_low_stock_alert_if_needed(item)
    return movement

