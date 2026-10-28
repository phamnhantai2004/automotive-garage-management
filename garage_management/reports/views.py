"""
reports/views.py – Các views cho Báo cáo hoạt động và doanh thu (US-22).
Chỉ Manager có quyền truy cập.
"""

from datetime import timedelta
import json

from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import render
from django.utils import timezone

from accounts.permissions import require_manager

from .forms import DateRangeForm
from .selectors import (
    get_completed_orders_summary,
    get_payments_queryset,
    get_revenue_summary,
    get_service_usage_summary,
    get_vn_timezone,
    parse_date_range_vn,
)


def _get_dates_from_request(request):
    """Lấy cặp (from_date, to_date) hợp lệ hoặc mặc định 30 ngày gần nhất."""
    vn_tz = get_vn_timezone()
    today = timezone.now().astimezone(vn_tz).date()
    default_from = today - timedelta(days=29)

    from_date_raw = request.GET.get("from_date")
    to_date_raw = request.GET.get("to_date")

    if from_date_raw and to_date_raw:
        form = DateRangeForm(request.GET)
        if form.is_valid():
            return form.cleaned_data["from_date"], form.cleaned_data["to_date"], form
        else:
            return default_from, today, form

    initial_form = DateRangeForm(initial={"from_date": default_from, "to_date": today})
    return default_from, today, initial_form


@require_manager
def report_dashboard_view(request):
    """
    US-22: Dashboard báo cáo tổng quan.
    - 3 chỉ số chính: Tổng doanh thu, Số xe hoàn tất, Lượt dịch vụ thực hiện.
    - Biểu đồ Chart.js doanh thu theo ngày & cơ cấu dịch vụ.
    """
    from_date, to_date, form = _get_dates_from_request(request)
    start_dt, end_dt = parse_date_range_vn(from_date, to_date)

    revenue_data = get_revenue_summary(start_dt, end_dt)
    orders_data = get_completed_orders_summary(start_dt, end_dt)
    service_data = get_service_usage_summary(start_dt, end_dt)

    # Chuẩn bị dữ liệu cho Chart.js
    daily_rev = revenue_data["daily_revenue"]
    rev_labels = [item["date"] for item in daily_rev]
    rev_values = [item["total"] for item in daily_rev]

    top_srv = service_data["top_services"]
    srv_labels = [item["name_snapshot"] for item in top_srv]
    srv_values = [item["total_qty"] for item in top_srv]

    context = {
        "form": form,
        "from_date": from_date,
        "to_date": to_date,
        "revenue": revenue_data,
        "orders_count": orders_data["count"],
        "service_count": service_data["total_count"],
        "top_services": top_srv,
        "rev_labels_json": json.dumps(rev_labels),
        "rev_values_json": json.dumps(rev_values),
        "srv_labels_json": json.dumps(srv_labels),
        "srv_values_json": json.dumps(srv_values),
    }
    return render(request, "reports/dashboard.html", context)


@require_manager
def report_payment_list_view(request):
    """Bảng chi tiết các khoản thu trong kỳ (drill-down doanh thu)."""
    from_date, to_date, form = _get_dates_from_request(request)
    start_dt, end_dt = parse_date_range_vn(from_date, to_date)

    payments = get_payments_queryset(start_dt, end_dt)
    revenue_data = get_revenue_summary(start_dt, end_dt)

    paginator = Paginator(payments, 20)
    page = paginator.get_page(request.GET.get("page"))

    return render(request, "reports/payment_list.html", {
        "form": form,
        "from_date": from_date,
        "to_date": to_date,
        "page": page,
        "revenue": revenue_data,
    })


@require_manager
def report_completed_orders_view(request):
    """Bảng chi tiết các xe đã bàn giao trong kỳ (drill-down xe hoàn tất)."""
    from_date, to_date, form = _get_dates_from_request(request)
    start_dt, end_dt = parse_date_range_vn(from_date, to_date)

    orders_data = get_completed_orders_summary(start_dt, end_dt)

    paginator = Paginator(orders_data["handovers"], 20)
    page = paginator.get_page(request.GET.get("page"))

    return render(request, "reports/completed_orders.html", {
        "form": form,
        "from_date": from_date,
        "to_date": to_date,
        "page": page,
        "total_count": orders_data["count"],
    })


@require_manager
def report_service_usage_view(request):
    """Bảng chi tiết các dịch vụ đã thực hiện trong kỳ (drill-down dịch vụ)."""
    from_date, to_date, form = _get_dates_from_request(request)
    start_dt, end_dt = parse_date_range_vn(from_date, to_date)

    service_data = get_service_usage_summary(start_dt, end_dt)

    return render(request, "reports/service_usage.html", {
        "form": form,
        "from_date": from_date,
        "to_date": to_date,
        "total_count": service_data["total_count"],
        "top_services": service_data["top_services"],
    })
