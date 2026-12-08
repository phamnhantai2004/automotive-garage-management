"""
catalog/urls.py
"""

from django.urls import path

from . import views

app_name = "catalog"

urlpatterns = [
    path("", views.catalog_list_view, name="catalog_list"),
    path("create/", views.catalog_create_view, name="catalog_create"),
    path("<int:pk>/edit/", views.catalog_update_view, name="catalog_update"),
    path("<int:pk>/stock/", views.stock_adjust_view, name="stock_adjust"),
    path("stock-history/", views.stock_history_view, name="stock_history"),
]
