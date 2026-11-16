"""
core/urls.py
"""

from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("", views.home_view, name="home"),
    path("dashboard/customer/", views.dashboard_customer_view, name="dashboard_customer"),
    path("dashboard/technician/", views.dashboard_technician_view, name="dashboard_technician"),
    path("dashboard/manager/", views.dashboard_manager_view, name="dashboard_manager"),
    path("notifications/", views.notification_list_view, name="notification_list"),
    path("notifications/<int:pk>/go/", views.notification_go_view, name="notification_go"),
    path("notifications/mark-all-read/", views.notification_mark_all_read_view, name="notification_mark_all_read"),
]
