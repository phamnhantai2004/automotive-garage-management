"""
appointments/urls.py
"""

from django.urls import path

from . import views

app_name = "appointments"

urlpatterns = [
    path("", views.appointment_list_view, name="appointment_list"),
    path("book/", views.appointment_book_view, name="appointment_book"),
    path("manage/", views.appointment_manage_view, name="appointment_manage"),
    path("<int:pk>/", views.appointment_detail_view, name="appointment_detail"),
    path("<int:pk>/cancel/", views.appointment_cancel_view, name="appointment_cancel"),
    path("<int:pk>/confirm/", views.appointment_confirm_view, name="appointment_confirm"),
    path("<int:pk>/noshow/", views.appointment_noshow_view, name="appointment_noshow"),
]
