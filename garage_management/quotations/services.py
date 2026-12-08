"""
quotations/services.py – Business logic cho báo giá (US-12, 13).
"""

from decimal import Decimal
from django.db import transaction
from django.utils import timezone

from audit.services import log_event
from garage_management.api_utils import BusinessError

from .models import Quotation, QuotationLine


@transaction.atomic
def create_quotation(*, actor, order, kind=Quotation.KIND_BASE):
    """
    US-12: Tạo báo giá.
    BASE: cho phiếu sau khi kiểm tra.
    SUPPLEMENT: cho phiếu đang sửa chữa (US-16).
    """
    if actor.role not in ("manager", "technician") and not getattr(actor, "is_superuser", False):
        raise BusinessError("Chỉ quản lý hoặc kỹ thuật viên mới được lập báo giá.", code="FORBIDDEN", status=403)

    if kind == Quotation.KIND_BASE and order.status not in ("RECEIVED", "INSPECTING", "WAITING_APPROVAL"):
        raise BusinessError("Phiếu không ở trạng thái phù hợp để lập báo giá gốc.", code="INVALID_STATUS")
    elif kind == Quotation.KIND_SUPPLEMENT and order.status != "REPAIRING":
        raise BusinessError("Báo giá phát sinh chỉ được lập khi phiếu đang sửa chữa.", code="INVALID_STATUS")

    # Kiểm tra phiên bản trước đó cùng loại để tăng revision và đánh dấu SUPERSEDED nếu cần
    prev_quote = (
        Quotation.objects.select_for_update()
        .filter(order=order, kind=kind)
        .order_by("-revision", "-id")
        .first()
    )
    if prev_quote:
        series_id = prev_quote.series_id
        revision = prev_quote.revision + 1
        Quotation.objects.filter(
            order=order,
            kind=kind,
            status__in=[Quotation.STATUS_DRAFT, Quotation.STATUS_PENDING],
        ).update(status=Quotation.STATUS_SUPERSEDED)
    else:
        import uuid
        series_id = uuid.uuid4()
        revision = 1

    quote = Quotation.objects.create(
        order=order,
        series_id=series_id,
        revision=revision,
        kind=kind,
        status=Quotation.STATUS_DRAFT,
        created_by=actor,
    )
    return quote


@transaction.atomic
def create_and_send_quotation(*, actor, order, kind=Quotation.KIND_BASE, items_data=None):
    """
    Kỹ thuật viên hoặc Quản lý lập báo giá gốc (hoặc phát sinh) kèm danh sách dịch vụ/phụ tùng
    và GỬI TRỰC TIẾP cho khách hàng (status=PENDING, không qua bước lưu nháp).
    """
    if not items_data:
        raise BusinessError(
            "Vui lòng chọn ít nhất một dịch vụ hoặc phụ tùng để lập và gửi báo giá cho khách hàng.",
            code="EMPTY_QUOTATION",
        )

    quote = create_quotation(actor=actor, order=order, kind=kind)
    add_multiple_quotation_lines(
        actor=actor,
        quotation_id=quote.pk,
        items_data=items_data,
    )
    return send_quotation(actor=actor, quotation_id=quote.pk)


@transaction.atomic
def add_quotation_line(*, actor, quotation_id, catalog_item_id, quantity=1, unit_price=None, is_mandatory=None):
    """
    US-12: Thêm một dòng vào báo giá nháp.
    Lấy snapshot từ CatalogItem (mã, tên, loại, ĐVT, đơn giá).
    is_mandatory: nếu được chỉ định (True/False) thì ưu tiên dùng giá trị này;
                  nếu None thì fallback về item.is_mandatory.
    """
    from decimal import Decimal
    from catalog.models import CatalogItem

    if actor.role not in ("manager", "technician"):
        raise BusinessError("Chỉ quản lý hoặc kỹ thuật viên mới được chỉnh sửa báo giá.", code="FORBIDDEN", status=403)

    try:
        quote = Quotation.objects.select_for_update().get(pk=quotation_id)
    except Quotation.DoesNotExist:
        raise BusinessError("Không tìm thấy báo giá.", code="NOT_FOUND", status=404)

    if quote.status != Quotation.STATUS_DRAFT:
        raise BusinessError("Chỉ có thể thêm dòng khi báo giá ở trạng thái Nháp.", code="INVALID_STATUS")

    try:
        item = CatalogItem.objects.get(pk=catalog_item_id)
    except CatalogItem.DoesNotExist:
        raise BusinessError("Hạng mục danh mục không tồn tại.", code="NOT_FOUND", status=404)

    qty = int(quantity)
    if qty <= 0:
        raise BusinessError("Số lượng phải là số nguyên dương.", code="INVALID_QUANTITY")

    if unit_price is None or unit_price == "":
        price = item.reference_price
    else:
        price = Decimal(str(unit_price))

    if price < 0:
        raise BusinessError("Đơn giá không được âm.", code="INVALID_PRICE")

    # Xác định trạng thái bắt buộc: ưu tiên giá trị chỉ định/đề xuất, fallback về item
    mand = bool(is_mandatory) if is_mandatory is not None else item.is_mandatory

    line = QuotationLine.objects.create(
        quotation=quote,
        catalog_item=item,
        code_snapshot=item.code,
        name_snapshot=item.name,
        kind_snapshot=item.kind,
        unit_snapshot=item.unit,
        quantity=qty,
        unit_price=price,
        is_mandatory=mand,
    )
    return line


@transaction.atomic
def remove_quotation_line(*, actor, line_id):
    """US-12: Xóa dòng khỏi báo giá nháp."""
    if actor.role not in ("manager", "technician"):
        raise BusinessError("Chỉ quản lý hoặc kỹ thuật viên mới được chỉnh sửa báo giá.", code="FORBIDDEN", status=403)

    try:
        line = QuotationLine.objects.select_related("quotation").get(pk=line_id)
    except QuotationLine.DoesNotExist:
        raise BusinessError("Không tìm thấy dòng báo giá.", code="NOT_FOUND", status=404)

    if line.quotation.status != Quotation.STATUS_DRAFT:
        raise BusinessError("Chỉ có thể xóa dòng khi báo giá ở trạng thái Nháp.", code="INVALID_STATUS")

    line.delete()
    return True


@transaction.atomic
def update_quotation_line(*, actor, line_id, quantity=None, unit_price=None):
    """Cập nhật số lượng và/hoặc đơn giá của dòng báo giá nháp."""
    if actor.role not in ("manager", "technician"):
        raise BusinessError("Chỉ quản lý hoặc kỹ thuật viên mới được chỉnh sửa báo giá.", code="FORBIDDEN", status=403)

    try:
        line = QuotationLine.objects.select_related("quotation").get(pk=line_id)
    except QuotationLine.DoesNotExist:
        raise BusinessError("Không tìm thấy dòng báo giá.", code="NOT_FOUND", status=404)

    if line.quotation.status != Quotation.STATUS_DRAFT:
        raise BusinessError("Chỉ có thể chỉnh sửa dòng khi báo giá ở trạng thái Nháp.", code="INVALID_STATUS")

    update_fields = []
    if quantity is not None and str(quantity).strip() != "":
        qty = int(quantity)
        if qty <= 0:
            raise BusinessError("Số lượng phải là số nguyên dương.", code="INVALID_QUANTITY")
        line.quantity = qty
        update_fields.append("quantity")

    if unit_price is not None and str(unit_price).strip() != "":
        price = Decimal(str(unit_price))
        if price < 0:
            raise BusinessError("Đơn giá không được âm.", code="INVALID_PRICE")
        line.unit_price = price
        update_fields.append("unit_price")

    if update_fields:
        line.save(update_fields=update_fields)
    return line


# Tương thích ngược với tên cũ
update_quotation_line_quantity = update_quotation_line


@transaction.atomic
def add_multiple_quotation_lines(*, actor, quotation_id, items_data):
    """
    Thêm nhiều dịch vụ / linh kiện vào báo giá nháp cùng lúc.
    items_data: danh sách dict gồm {'catalog_item_id': id, 'quantity': qty}
    """
    if actor.role not in ("manager", "technician"):
        raise BusinessError("Chỉ quản lý hoặc kỹ thuật viên mới được chỉnh sửa báo giá.", code="FORBIDDEN", status=403)

    created_lines = []
    for item_info in items_data:
        cid = item_info.get("catalog_item_id")
        qty = item_info.get("quantity", 1)
        price = item_info.get("unit_price")
        is_mand = item_info.get("is_mandatory")
        if cid:
            line = add_quotation_line(
                actor=actor,
                quotation_id=quotation_id,
                catalog_item_id=cid,
                quantity=qty,
                unit_price=price,
                is_mandatory=is_mand,
            )
            created_lines.append(line)
    return created_lines


@transaction.atomic
def send_quotation(*, actor, quotation_id):
    """
    US-12: Gửi báo giá cho khách.
    Bản đã gửi trở thành bất biến (status=PENDING).
    """
    if actor.role not in ("manager", "technician"):
        raise BusinessError("Chỉ quản lý hoặc kỹ thuật viên mới được gửi báo giá.", code="FORBIDDEN", status=403)

    try:
        quote = Quotation.objects.select_for_update().get(pk=quotation_id)
    except Quotation.DoesNotExist:
        raise BusinessError("Không tìm thấy báo giá.", code="NOT_FOUND", status=404)

    if quote.status != Quotation.STATUS_DRAFT:
        raise BusinessError("Chỉ gửi báo giá ở trạng thái Nháp.", code="INVALID_STATUS")

    if not quote.lines.exists():
        raise BusinessError("Báo giá phải có ít nhất một dòng.", code="EMPTY_QUOTATION")

    quote.status = Quotation.STATUS_PENDING
    quote.sent_at = timezone.now()
    quote.save(update_fields=["status", "sent_at"])

    # Chuyển order sang WAITING_APPROVAL nếu là BASE
    order = quote.order
    if quote.kind == Quotation.KIND_BASE:
        order.status = "WAITING_APPROVAL"
        order.save(update_fields=["status", "updated_at"])

    log_event(
        actor=actor,
        action="QUOTATION_SENT",
        order=order,
        details={"quotation_id": quote.pk, "kind": quote.kind},
    )

    if order.customer.user_id:
        from django.urls import reverse
        from core.services import notify_user
        notify_user(
            recipient=order.customer.user,
            title=f"Báo giá mới #{quote.pk} chờ bạn duyệt",
            message=f"Xe {order.vehicle.plate_normalized} (Phiếu {order.code}) đã có báo giá chi tiết.",
            link=reverse("quotations:quotation_detail", args=[quote.pk]),
            icon="bi-receipt-cutoff",
            color="warning",
        )

    return quote


@transaction.atomic
def decide_quotation(*, actor, quotation_id, decision, note="", channel="PORTAL", confirmed_person="", accepted_line_ids=None):
    """
    US-13: Khách duyệt/từ chối; manager ghi nhận xác nhận trực tiếp (channel=DIRECT).
    Khi ACCEPTED: Khách có thể chọn lọc các dòng chấp thuận qua accepted_line_ids.
    Chỉ các dòng được chấp thuận mới tạo WorkTask và tính tiền.
    """
    from workshop.models import WorkTask

    if decision not in ("ACCEPTED", "REJECTED"):
        raise BusinessError("Quyết định không hợp lệ.", code="INVALID_INPUT")

    try:
        quote = Quotation.objects.select_for_update().get(pk=quotation_id)
    except Quotation.DoesNotExist:
        raise BusinessError("Không tìm thấy báo giá.", code="NOT_FOUND", status=404)

    if quote.status != Quotation.STATUS_PENDING:
        raise BusinessError("Chỉ quyết định báo giá đang Chờ duyệt.", code="INVALID_STATUS")

    # Kiểm tra quyền
    if actor.role == "customer":
        channel = "PORTAL"
        if not hasattr(actor, "customer_profile") or quote.order.customer_id != actor.customer_profile.id:
            raise BusinessError("Bạn không có quyền quyết định báo giá này.", code="FORBIDDEN", status=403)
    elif actor.role == "manager":
        # Quản lý xác nhận trực tiếp
        if channel == "DIRECT" and not confirmed_person:
            confirmed_person = "Khách hàng xác nhận trực tiếp/qua điện thoại"
    else:
        raise BusinessError("Bạn không có quyền quyết định báo giá.", code="FORBIDDEN", status=403)

    now = timezone.now()
    quote.status = decision
    quote.decided_by = actor
    quote.decided_at = now
    quote.decision_note = note or ""
    quote.decision_channel = channel
    quote.confirmed_person = confirmed_person or ""
    quote.save(update_fields=["status", "decided_by", "decided_at", "decision_note", "decision_channel", "confirmed_person"])

    if decision == "ACCEPTED":
        all_lines = list(quote.lines.all())
        if accepted_line_ids is not None:
            # Khách hoặc quản lý chỉ định danh sách dòng được chấp thuận;
            # Các dòng bắt buộc (is_mandatory=True) luôn được tự động chấp thuận khi khách đồng ý sửa chữa.
            selected_ids = {int(lid) for lid in accepted_line_ids if str(lid).isdigit()}
            mandatory_ids = {line.pk for line in all_lines if line.is_mandatory}
            selected_ids = selected_ids | mandatory_ids
            if not selected_ids:
                raise BusinessError("Vui lòng chọn ít nhất một hạng mục để duyệt hoặc chọn Từ chối báo giá.", code="NO_LINE_SELECTED")

            for line in all_lines:
                is_selected = line.pk in selected_ids or line.is_mandatory
                if line.is_accepted != is_selected:
                    line.is_accepted = is_selected
                    line.save(update_fields=["is_accepted"])
        else:
            # Mặc định chấp thuận tất cả nếu không lọc
            for line in all_lines:
                if not line.is_accepted:
                    line.is_accepted = True
                    line.save(update_fields=["is_accepted"])

        accepted_lines = list(quote.lines.filter(is_accepted=True))
        if not accepted_lines:
            raise BusinessError("Báo giá không có hạng mục nào được chấp thuận.", code="NO_ACCEPTED_LINES")

        # Tạo task cho từng dòng được chấp thuận
        for line in accepted_lines:
            if not hasattr(line, "work_task"):
                WorkTask.objects.create(
                    order=quote.order,
                    kind=WorkTask.KIND_REPAIR,
                    quote_line=line,
                    description=f"[{line.kind_snapshot}] {line.name_snapshot} (x{line.quantity})",
                    status=WorkTask.STATUS_TODO,
                )

        # Chuyển order sang REPAIRING
        order = quote.order
        if order.status != "REPAIRING":
            order.status = "REPAIRING"
            order.save(update_fields=["status", "updated_at"])

    log_event(
        actor=actor,
        action=f"QUOTATION_{decision}",
        order=quote.order,
        details={
            "quotation_id": quote.pk,
            "channel": channel,
            "decision": decision,
            "accepted_lines_count": quote.lines.filter(is_accepted=True).count() if decision == "ACCEPTED" else 0,
        },
    )

    from django.urls import reverse
    from core.services import notify_managers
    notify_managers(
        title=f"Báo giá #{quote.pk} đã {'được duyệt' if decision == 'ACCEPTED' else 'bị từ chối'}",
        message=f"Xe {quote.order.vehicle.plate_normalized} (Phiếu {quote.order.code}).",
        link=reverse("quotations:quotation_detail", args=[quote.pk]),
        icon="bi-check-circle-fill" if decision == "ACCEPTED" else "bi-x-circle-fill",
        color="success" if decision == "ACCEPTED" else "danger",
        exclude_user=actor if actor.role == "manager" else None,
    )

    return quote

