"""
reports/urls.py – Định tuyến URL cho Báo cáo hoạt động và doanh thu.
"""

from django.urls import path
from . import views

app_name = "reports"

urlpatterns = [
    path("", views.report_dashboard_view, name="dashboard"),
    path("payments/", views.report_payment_list_view, name="payment_list"),
    path("completed-orders/", views.report_completed_orders_view, name="completed_orders"),
    path("service-usage/", views.report_service_usage_view, name="service_usage"),
]
