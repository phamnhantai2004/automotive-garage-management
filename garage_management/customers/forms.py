"""
customers/forms.py – Forms cho xe và hồ sơ khách hàng.
"""

from django import forms

from .models import CustomerProfile, Vehicle


class VehicleForm(forms.ModelForm):
    """Form thêm / sửa xe của khách hàng."""

    plate_raw = forms.CharField(
        label="Biển số xe",
        max_length=20,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "VD: 51A-12345",
        }),
        help_text="Nhập biển số, hệ thống tự chuẩn hóa (bỏ ký tự phân cách, viết hoa).",
    )

    class Meta:
        model = Vehicle
        fields = ["brand", "model", "manufacture_year"]
        widgets = {
            "brand": forms.TextInput(attrs={"class": "form-control", "placeholder": "Toyota"}),
            "model": forms.TextInput(attrs={"class": "form-control", "placeholder": "Camry"}),
            "manufacture_year": forms.NumberInput(attrs={"class": "form-control", "min": 1900, "max": 2030}),
        }
        labels = {
            "brand": "Hãng xe",
            "model": "Dòng xe",
            "manufacture_year": "Năm sản xuất",
        }

    def __init__(self, *args, instance=None, **kwargs):
        super().__init__(*args, instance=instance, **kwargs)
        if instance:
            self.fields["plate_raw"].initial = instance.plate_normalized

    def clean_plate_raw(self):
        raw = self.cleaned_data.get("plate_raw", "")
        normalized = Vehicle.normalize_plate(raw)
        if not normalized:
            raise forms.ValidationError("Biển số không hợp lệ.")
        return normalized

    def save(self, commit=True):
        vehicle = super().save(commit=False)
        vehicle.plate_normalized = self.cleaned_data["plate_raw"]
        if commit:
            vehicle.save()
        return vehicle


class CustomerProfileUpdateForm(forms.ModelForm):
    """Form cập nhật hồ sơ khách hàng (chỉ dành cho Admin)."""

    class Meta:
        model = CustomerProfile
        fields = ["full_name", "phone", "address", "is_active"]
        widgets = {
            "full_name": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "Nhập họ và tên khách hàng",
            }),
            "phone": forms.TextInput(attrs={
                "class": "form-control",
                "placeholder": "VD: 0901234567",
            }),
            "address": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 3,
                "placeholder": "Nhập địa chỉ liên hệ...",
            }),
            "is_active": forms.CheckboxInput(attrs={
                "class": "form-check-input",
            }),
        }
        labels = {
            "full_name": "Họ và tên",
            "phone": "Số điện thoại",
            "address": "Địa chỉ",
            "is_active": "Hồ sơ đang hoạt động",
        }

    def clean_phone(self):
        import re
        phone = (self.cleaned_data.get("phone") or "").strip()
        if not re.match(r"^\+?[0-9]{10,15}$", phone):
            raise forms.ValidationError(
                "Số điện thoại phải gồm 10-15 chữ số, có thể bắt đầu bằng dấu +."
            )
        return phone
