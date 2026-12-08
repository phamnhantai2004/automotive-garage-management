"""
customers/urls.py
"""

from django.urls import path

from . import views

app_name = "customers"

urlpatterns = [
    path("", views.customer_list_view, name="customer_list"),
    path("<int:pk>/", views.customer_detail_view, name="customer_detail"),
    path("<int:pk>/edit/", views.customer_update_view, name="customer_update"),
    path("vehicles/", views.vehicle_list_view, name="vehicle_list"),
    path("vehicles/add/", views.vehicle_create_view, name="vehicle_create"),
    path("vehicles/<int:pk>/edit/", views.vehicle_update_view, name="vehicle_update"),
    path("vehicles/<int:pk>/remind/", views.vehicle_remind_maintenance_view, name="vehicle_remind"),
    path("vehicles/<int:pk>/", views.vehicle_detail_view, name="vehicle_detail"),
]
