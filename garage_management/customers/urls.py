"""
customers/urls.py
"""

from django.urls import path

from . import views

app_name = "customers"

urlpatterns = [
    path("vehicles/", views.vehicle_list_view, name="vehicle_list"),
    path("vehicles/add/", views.vehicle_create_view, name="vehicle_create"),
    path("vehicles/<int:pk>/edit/", views.vehicle_update_view, name="vehicle_update"),
    path("vehicles/<int:pk>/", views.vehicle_detail_view, name="vehicle_detail"),
]
