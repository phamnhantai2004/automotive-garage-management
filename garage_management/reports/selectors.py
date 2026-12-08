"""
reports/selectors.py – Truy vấn tổng hợp dữ liệu báo cáo và phân tích (US-22).
Thực hiện chuyển đổi ngày Việt Nam sang khoảng UTC nửa mở [start, end).
"""

from collections import defaultdict
from datetime import datetime, time, timedelta
from decimal import Decimal
import zoneinfo

from django.db.models import F, Sum
from django.utils import timezone

from payments.models import Payment
from quotations.models import Quotation, QuotationLine
from workshop.models import Handover, RepairOrder


def get_vn_timezone():
    """Lấy timezone Việt Nam (Asia/Ho_Chi_Minh)."""
    try:
        return zoneinfo.ZoneInfo("Asia/Ho_Chi_Minh")
    except Exception:
        return timezone.get_current_timezone()


def parse_date_range_vn(from_date, to_date):
    """
    Chuyển cặp date (theo giờ VN) thành datetime có tzinfo nửa mở [start_dt, end_dt).
    - start_dt: 00:00:00 của from_date tại VN
    - end_dt: 00:00:00 của (to_date + 1 ngày) tại VN
    """
    vn_tz = get_vn_timezone()
    start_dt = datetime.combine(from_date, time.min, tzinfo=vn_tz)
    end_dt = datetime.combine(to_date + timedelta(days=1), time.min, tzinfo=vn_tz)
    return start_dt, end_dt


def get_revenue_summary(start_dt, end_dt):
    """
    Tổng hợp doanh thu trong kỳ [start_dt, end_dt).
    Tổng hợp theo Payment.amount thực nhận đã được CONFIRMED, không tính khoản chờ xác nhận hoặc đã hoàn cọc.
    """
    payments = Payment.objects.filter(
        paid_at__gte=start_dt,
        paid_at__lt=end_dt,
        status=Payment.STATUS_CONFIRMED,
    )

    total_revenue = payments.aggregate(total=Sum("amount"))["total"] or Decimal(0)
    cash_revenue = payments.filter(method=Payment.METHOD_CASH).aggregate(total=Sum("amount"))["total"] or Decimal(0)
    transfer_revenue = payments.filter(method=Payment.METHOD_TRANSFER).aggregate(total=Sum("amount"))["total"] or Decimal(0)
    payment_count = payments.count()

    # Gom nhóm theo ngày để vẽ biểu đồ
    vn_tz = get_vn_timezone()
    daily_map = defaultdict(lambda: Decimal(0))
    for p in payments.values("paid_at", "amount"):
        local_date_str = p["paid_at"].astimezone(vn_tz).strftime("%Y-%m-%d")
        daily_map[local_date_str] += p["amount"]

    # Sắp xếp theo ngày tăng dần
    sorted_days = sorted(daily_map.keys())
    daily_revenue = [
        {"date": day, "total": float(daily_map[day])}
        for day in sorted_days
    ]

    return {
        "total_revenue": total_revenue,
        "cash_revenue": cash_revenue,
        "transfer_revenue": transfer_revenue,
        "payment_count": payment_count,
        "daily_revenue": daily_revenue,
    }


def get_completed_orders_summary(start_dt, end_dt):
    """
    Tổng hợp phiếu sửa chữa đã hoàn tất bàn giao trong kỳ [start_dt, end_dt).
    Tính theo Handover.delivered_at.
    """
    handovers = (
        Handover.objects
        .filter(delivered_at__gte=start_dt, delivered_at__lt=end_dt)
        .select_related("order__vehicle__customer", "delivered_by")
        .order_by("-delivered_at")
    )
    return {
        "count": handovers.count(),
        "handovers": handovers,
    }


def get_service_usage_summary(start_dt, end_dt):
    """
    Tổng hợp số lượng dịch vụ (SERVICE) đã thực hiện cho các xe bàn giao trong kỳ.
    - Chỉ tính các dòng có kind_snapshot='SERVICE' trên báo giá ACCEPTED của các xe bàn giao trong kỳ.
    - Loại trừ hoàn toàn phụ tùng (PART) và các báo giá cũ/từ chối.
    """
    order_ids = (
        Handover.objects
        .filter(delivered_at__gte=start_dt, delivered_at__lt=end_dt)
        .values_list("order_id", flat=True)
    )

    service_lines = QuotationLine.objects.filter(
        quotation__order_id__in=order_ids,
        quotation__status=Quotation.STATUS_ACCEPTED,
        kind_snapshot="SERVICE",
    )

    total_service_count = service_lines.aggregate(total=Sum("quantity"))["total"] or 0

    # Top dịch vụ theo số lượng và thành tiền
    top_services = (
        service_lines
        .values("code_snapshot", "name_snapshot", "unit_snapshot")
        .annotate(
            total_qty=Sum("quantity"),
            total_amount=Sum(F("quantity") * F("unit_price")),
        )
        .order_by("-total_qty", "-total_amount")[:10]
    )

    return {
        "total_count": total_service_count,
        "top_services": list(top_services),
    }


def get_payments_queryset(start_dt, end_dt):
    """Danh sách chi tiết các khoản thu đã xác nhận trong kỳ."""
    return (
        Payment.objects
        .filter(paid_at__gte=start_dt, paid_at__lt=end_dt, status=Payment.STATUS_CONFIRMED)
        .select_related("order__vehicle__customer", "received_by")
        .order_by("-paid_at")
    )
