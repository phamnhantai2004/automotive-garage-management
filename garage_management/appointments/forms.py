"""
appointments/forms.py – Forms cho đặt lịch, xác nhận, hủy.
"""

from django import forms
from django.utils import timezone

from .models import Appointment, AppointmentSlot


class BookAppointmentForm(forms.Form):
    """Form đặt lịch hẹn (US-07)."""

    slot = forms.ModelChoiceField(
        queryset=AppointmentSlot.objects.none(),
        label="Khung tiếp nhận",
        widget=forms.Select(attrs={"class": "form-select"}),
        empty_label="-- Chọn khung giờ --",
    )
    need = forms.CharField(
        label="Nhu cầu / Mô tả vấn đề",
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 3}),
        help_text="Mô tả ngắn gọn tình trạng xe và dịch vụ cần thực hiện.",
    )

    def __init__(self, vehicle, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.vehicle = vehicle
        now = timezone.now()
        available_slots = AppointmentSlot.objects.filter(
            start_at__gt=now,
            is_open=True,
        ).order_by("start_at")
        self.fields["slot"].queryset = available_slots
        self.fields["slot"].label_from_instance = lambda obj: (
            f"{timezone.localtime(obj.start_at).strftime('%d/%m/%Y')} từ "
            f"{timezone.localtime(obj.start_at).strftime('%H:%M')} đến "
            f"{timezone.localtime(obj.end_at).strftime('%H:%M')} "
            f"(Còn {obj.capacity - obj.occupancy()}/{obj.capacity} chỗ)"
        )

    def clean_slot(self):
        slot = self.cleaned_data.get("slot")
        if slot:
            if slot.start_at <= timezone.now():
                raise forms.ValidationError("Khung giờ này đã qua.")
            if not slot.is_open:
                raise forms.ValidationError("Khung giờ này không còn nhận lịch.")
        return slot


class CancelAppointmentForm(forms.Form):
    """Form hủy lịch hẹn (US-09)."""

    reason = forms.CharField(
        label="Lý do hủy",
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2}),
        help_text="Vui lòng ghi rõ lý do hủy lịch.",
    )


class AppointmentFilterForm(forms.Form):
    """Form lọc danh sách lịch hẹn."""

    STATUS_CHOICES = [("", "Tất cả")] + Appointment.STATUS_CHOICES
    date = forms.DateField(
        label="Ngày",
        required=False,
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}),
    )
    status = forms.ChoiceField(
        label="Trạng thái",
        choices=STATUS_CHOICES,
        required=False,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
