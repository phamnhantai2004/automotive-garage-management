"""
accounts/forms.py – Forms cho đăng ký, đăng nhập, đổi mật khẩu và quản lý kỹ thuật viên.
"""

from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from .models import User


class RegisterCustomerForm(forms.Form):
    """Form đăng ký tài khoản khách hàng."""

    full_name = forms.CharField(
        label="Họ và tên",
        max_length=100,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Nguyễn Văn A"}),
    )
    phone = forms.CharField(
        label="Số điện thoại",
        max_length=16,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "0901234567"}),
    )
    email = forms.EmailField(
        label="Email",
        widget=forms.EmailInput(attrs={"class": "form-control", "placeholder": "email@example.com"}),
    )
    password = forms.CharField(
        label="Mật khẩu",
        widget=forms.PasswordInput(attrs={"class": "form-control", "placeholder": "••••••••"}),
    )
    confirm_password = forms.CharField(
        label="Xác nhận mật khẩu",
        widget=forms.PasswordInput(attrs={"class": "form-control", "placeholder": "••••••••"}),
    )

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email=email).exists():
            raise ValidationError("Email này đã được đăng ký.")
        return email

    def clean_password(self):
        password = self.cleaned_data.get("password")
        if password:
            validate_password(password)
        return password

    def clean(self):
        cleaned = super().clean()
        pw = cleaned.get("password")
        cpw = cleaned.get("confirm_password")
        if pw and cpw and pw != cpw:
            self.add_error("confirm_password", "Hai mật khẩu không khớp.")
        return cleaned


class LoginForm(forms.Form):
    """Form đăng nhập bằng email."""

    email = forms.EmailField(
        label="Email",
        widget=forms.EmailInput(attrs={"class": "form-control", "placeholder": "email@example.com", "autofocus": True}),
    )
    password = forms.CharField(
        label="Mật khẩu",
        widget=forms.PasswordInput(attrs={"class": "form-control", "placeholder": "Nhập mật khẩu của bạn"}),
    )
    next = forms.CharField(widget=forms.HiddenInput, required=False)

    def clean(self):
        cleaned = super().clean()
        email = cleaned.get("email", "").strip().lower()
        password = cleaned.get("password", "")
        if email and password:
            user = authenticate(username=email, password=password)
            if user is None:
                raise ValidationError("Email hoặc mật khẩu không đúng.")
            if not user.is_active:
                raise ValidationError("Tài khoản đã bị khóa.")
            cleaned["user"] = user
        return cleaned


class ProfileUpdateForm(forms.ModelForm):
    """Form cập nhật thông tin cá nhân."""

    class Meta:
        model = User
        fields = ["full_name", "phone"]
        widgets = {
            "full_name": forms.TextInput(attrs={"class": "form-control"}),
            "phone": forms.TextInput(attrs={"class": "form-control"}),
        }


class ChangePasswordForm(forms.Form):
    """Form đổi mật khẩu (yêu cầu mật khẩu hiện tại)."""

    current_password = forms.CharField(
        label="Mật khẩu hiện tại",
        widget=forms.PasswordInput(attrs={"class": "form-control"}),
    )
    new_password = forms.CharField(
        label="Mật khẩu mới",
        widget=forms.PasswordInput(attrs={"class": "form-control"}),
    )
    confirm_password = forms.CharField(
        label="Xác nhận mật khẩu mới",
        widget=forms.PasswordInput(attrs={"class": "form-control"}),
    )

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_current_password(self):
        current = self.cleaned_data.get("current_password")
        if not self.user.check_password(current):
            raise ValidationError("Mật khẩu hiện tại không đúng.")
        return current

    def clean_new_password(self):
        new_pw = self.cleaned_data.get("new_password")
        if new_pw:
            validate_password(new_pw, self.user)
        return new_pw

    def clean(self):
        cleaned = super().clean()
        new_pw = cleaned.get("new_password")
        confirm = cleaned.get("confirm_password")
        if new_pw and confirm and new_pw != confirm:
            self.add_error("confirm_password", "Hai mật khẩu mới không khớp.")
        return cleaned


class TechnicianCreateForm(forms.Form):
    """Form manager tạo tài khoản kỹ thuật viên."""

    full_name = forms.CharField(
        label="Họ và tên",
        max_length=100,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    phone = forms.CharField(
        label="Số điện thoại",
        max_length=16,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    email = forms.EmailField(
        label="Email",
        widget=forms.EmailInput(attrs={"class": "form-control"}),
    )
    initial_password = forms.CharField(
        label="Mật khẩu khởi đầu",
        widget=forms.PasswordInput(attrs={"class": "form-control"}),
        help_text="Kỹ thuật viên phải đổi mật khẩu khi đăng nhập lần đầu.",
    )

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email=email).exists():
            raise ValidationError("Email này đã được sử dụng.")
        return email


class TechnicianUpdateForm(forms.ModelForm):
    """Form manager cập nhật thông tin kỹ thuật viên."""

    class Meta:
        model = User
        fields = ["full_name", "phone", "is_active"]
        widgets = {
            "full_name": forms.TextInput(attrs={"class": "form-control"}),
            "phone": forms.TextInput(attrs={"class": "form-control"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }
        labels = {
            "is_active": "Tài khoản đang hoạt động",
        }
