"""
quotations/urls.py
"""

from django.urls import path

from . import views

app_name = "quotations"

urlpatterns = [
    path("orders/<int:order_id>/quotations/", views.quotation_list_view, name="quotation_list"),
    path("orders/<int:order_id>/quotations/create/", views.quotation_create_view, name="quotation_create"),
    path("<int:pk>/", views.quotation_detail_view, name="quotation_detail"),
    path("<int:pk>/add-line/", views.quotation_add_line_view, name="quotation_add_line"),
    path("<int:pk>/add-multiple-lines/", views.quotation_add_multiple_lines_view, name="quotation_add_multiple_lines"),
    path("<int:pk>/update-line/<int:line_id>/", views.quotation_update_line_view, name="quotation_update_line"),
    path("<int:pk>/remove-line/<int:line_id>/", views.quotation_remove_line_view, name="quotation_remove_line"),
    path("<int:pk>/send/", views.quotation_send_view, name="quotation_send"),
    path("<int:pk>/decide/", views.quotation_decide_view, name="quotation_decide"),
    path("<int:pk>/print/", views.quotation_print_view, name="quotation_print"),
]

