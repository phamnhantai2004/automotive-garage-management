"""
payments/urls.py
"""

from django.urls import path

from . import views

app_name = "payments"

urlpatterns = [
    path("orders/<int:order_id>/pay/", views.payment_create_view, name="payment_create"),
    path("orders/<int:order_id>/handover/", views.handover_view, name="handover"),
]
