"""
workshop/urls.py – URL stubs (views sẽ được thêm ở G2 Sprint 2)
"""

from django.urls import path

from . import views

app_name = "workshop"

urlpatterns = [
    path("orders/", views.order_list_view, name="order_list"),
    path("orders/<int:pk>/", views.order_detail_view, name="order_detail"),
    path("orders/receive/", views.receive_vehicle_view, name="receive_vehicle"),
    path("orders/<int:pk>/assign/", views.assign_task_view, name="assign_task"),
    path("orders/<int:pk>/cancel/", views.order_cancel_view, name="order_cancel"),
    path("orders/<int:pk>/check/", views.order_completion_check_view, name="order_completion_check"),
    path("orders/<int:pk>/print-invoice/", views.order_print_invoice_view, name="order_print_invoice"),
    path("tasks/", views.task_list_view, name="task_list"),
    path("tasks/bulk-complete/", views.task_bulk_complete_view, name="task_bulk_complete"),
    path("tasks/<int:pk>/", views.task_detail_view, name="task_detail"),
    path("tasks/<int:pk>/start/", views.task_start_view, name="task_start"),
    path("tasks/<int:pk>/progress/", views.task_progress_view, name="task_progress"),
    path("tasks/<int:pk>/complete/", views.task_complete_view, name="task_complete"),
    path("tasks/<int:pk>/inspect/", views.inspection_save_view, name="inspection_save"),
    path("tasks/<int:pk>/suggest-items/", views.inspection_suggest_items_view, name="inspection_suggest_items"),
]

