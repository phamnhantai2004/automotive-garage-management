"""
accounts/urls.py
"""

from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("register/", views.register_view, name="register"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("profile/", views.profile_view, name="profile"),
    path("change-password/", views.change_password_view, name="change_password"),
    path("technicians/", views.technician_list_view, name="technician_list"),
    path("technicians/create/", views.technician_create_view, name="technician_create"),
    path("technicians/<int:pk>/edit/", views.technician_update_view, name="technician_update"),
]
