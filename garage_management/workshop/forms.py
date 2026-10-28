"""
workshop/forms.py – Forms cho tiếp nhận và kiểm tra.
"""

from django import forms
from django.utils import timezone

from accounts.selectors import get_active_technicians

from .models import WorkTask


class ReceiveVehicleForm(forms.Form):
    """Form tiếp nhận xe (US-10). Hỗ trợ cả lịch hẹn, xe có sẵn và khách vãng lai mới."""

    RECEIVE_CHOICES = [
        ("appointment", "Tiếp nhận theo lịch hẹn"),
        ("existing_vehicle", "Xe đã có trong hệ thống"),
        ("new_walkin", "Khách vãng lai / xe mới"),
    ]

    receive_type = forms.ChoiceField(
        choices=RECEIVE_CHOICES,
        initial="appointment",
        widget=forms.RadioSelect(attrs={"class": "form-check-input"}),
        label="Hình thức tiếp nhận",
    )

    appointment_id = forms.IntegerField(
        required=False,
        widget=forms.HiddenInput(),
    )
    vehicle_id = forms.IntegerField(
        required=False,
        widget=forms.HiddenInput(),
    )

    # Dành cho khách vãng lai mới
    walkin_plate = forms.CharField(
        label="Biển số xe",
        max_length=20,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "VD: 51A12345"}),
    )
    walkin_customer_name = forms.CharField(
        label="Tên khách hàng",
        max_length=100,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Họ và tên"}),
    )
    walkin_customer_phone = forms.CharField(
        label="Số điện thoại",
        max_length=16,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "09xxxxxxxx"}),
    )
    walkin_brand = forms.CharField(
        label="Hãng xe",
        max_length=100,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Toyota, Honda, ..."}),
    )
    walkin_model = forms.CharField(
        label="Dòng xe",
        max_length=100,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Camry, Civic, ..."}),
    )
    walkin_year = forms.IntegerField(
        label="Năm sản xuất",
        required=False,
        min_value=1990,
        max_value=2030,
        widget=forms.NumberInput(attrs={"class": "form-control", "placeholder": "2022"}),
    )

    # Thông tin tiếp nhận chung
    received_odometer = forms.IntegerField(
        label="Số km hiện tại",
        min_value=0,
        widget=forms.NumberInput(attrs={"class": "form-control"}),
    )
    initial_condition = forms.CharField(
        label="Tình trạng xe khi tiếp nhận",
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 3}),
    )
    request_text = forms.CharField(
        label="Yêu cầu của khách",
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 3}),
    )
    technician_id = forms.ModelChoiceField(
        queryset=None,
        label="Phân công KTV kiểm tra ban đầu (tùy chọn)",
        required=False,
        empty_label="-- Chọn KTV phụ trách (hoặc để trống để phân công sau) --",
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from accounts.models import User
        self.fields["technician_id"].queryset = User.objects.filter(
            role=User.ROLE_TECHNICIAN, is_active=True
        )

    def clean(self):
        cleaned = super().clean()
        rtype = cleaned.get("receive_type")
        if rtype == "appointment" and not cleaned.get("appointment_id"):
            raise forms.ValidationError("Cần chọn lịch hẹn đã xác nhận để tiếp nhận.")
        elif rtype == "existing_vehicle" and not cleaned.get("vehicle_id"):
            raise forms.ValidationError("Cần chọn xe có sẵn để tiếp nhận.")
        elif rtype == "new_walkin":
            if not cleaned.get("walkin_plate"):
                raise forms.ValidationError("Vui lòng nhập biển số xe cho khách vãng lai.")
        return cleaned


class AssignTaskForm(forms.Form):
    """Form phân công kỹ thuật viên (US-14)."""

    task_id = forms.CharField(required=False, widget=forms.HiddenInput)
    technician_id = forms.ModelChoiceField(
        queryset=None,
        label="Kỹ thuật viên",
        widget=forms.Select(attrs={"class": "form-select"}),
        to_field_name="id",
        empty_label="-- Chọn kỹ thuật viên --",
    )
    due_at = forms.DateTimeField(
        label="Hạn dự kiến",
        required=False,
        widget=forms.DateTimeInput(attrs={"class": "form-control", "type": "datetime-local"}),
    )
    reason = forms.CharField(
        label="Lý do phân công / ghi chú",
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from accounts.models import User
        self.fields["technician_id"].queryset = User.objects.filter(
            role=User.ROLE_TECHNICIAN, is_active=True
        )

    def clean_technician_id(self):
        tech = self.cleaned_data.get("technician_id")
        if tech:
            return tech.pk
        return None


class InspectionResultForm(forms.Form):
    """Form ghi kết quả kiểm tra (US-11)."""

    symptoms = forms.CharField(
        label="Triệu chứng khách mô tả",
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 3}),
    )
    findings = forms.CharField(
        label="Phát hiện khi kiểm tra",
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 3}),
    )
    recommendations = forms.CharField(
        label="Đề xuất sửa chữa",
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 3}),
    )


class TaskProgressForm(forms.ModelForm):
    """Form cập nhật tiến độ công việc."""

    class Meta:
        model = WorkTask
        fields = ["result"]
        widgets = {
            "result": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
        }
        labels = {"result": "Kết quả / tiến độ"}


class CancelOrderForm(forms.Form):
    """Form hủy phiếu trước sửa chữa (US-23)."""

    cancel_reason = forms.CharField(
        label="Lý do hủy phiếu",
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 3, "placeholder": "Nhập lý do hủy phiếu..."}),
    )
    confirm_return_car = forms.BooleanField(
        label="Xác nhận đã trả lại xe và giấy tờ cho khách hàng",
        required=True,
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
    )


class CompletionCheckForm(forms.Form):
    """Form kiểm tra hoàn tất sửa chữa (US-18)."""

    RESULT_CHOICES = [
        ("PASS", "Đạt yêu cầu – Sẵn sàng bàn giao (READY)"),
        ("FAIL", "Không đạt – Yêu cầu xử lý lại (REPAIRING)"),
    ]

    result = forms.ChoiceField(
        label="Kết quả kiểm tra",
        choices=RESULT_CHOICES,
        widget=forms.RadioSelect(attrs={"class": "form-check-input"}),
    )
    notes = forms.CharField(
        label="Ghi chú đánh giá / Chi tiết lỗi cần sửa (nếu FAIL)",
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 3}),
    )

