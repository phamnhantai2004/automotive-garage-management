from django.contrib import admin

from .models import CatalogItem


@admin.register(CatalogItem)
class CatalogItemAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "kind", "is_mandatory", "unit", "reference_price", "low_stock_threshold", "is_active")
    list_filter = ("kind", "is_mandatory", "is_active")
    search_fields = ("code", "name")
    ordering = ("kind", "-is_mandatory", "code")
