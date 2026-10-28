"""
URL configuration for garage_management project.
"""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("core.urls")),
    path("accounts/", include("accounts.urls")),
    path("customers/", include("customers.urls")),
    path("catalog/", include("catalog.urls")),
    path("appointments/", include("appointments.urls")),
    path("workshop/", include("workshop.urls")),
    path("quotations/", include("quotations.urls")),
    path("payments/", include("payments.urls")),
    path("reports/", include("reports.urls")),
]
