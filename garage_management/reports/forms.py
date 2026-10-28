"""
reports/forms.py – Form lọc thời gian cho báo cáo (US-22).
"""

from datetime import timedelta
from django import forms
from django.utils import timezone


class DateRangeForm(forms.Form):
    """Bộ lọc thời gian từ ngày đến ngày."""

    from_date = forms.DateField(
        label="Từ ngày",
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}),
        required=True,
    )
    to_date = forms.DateField(
        label="Đến ngày",
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}),
        required=True,
    )

    def clean(self):
        cleaned_data = super().clean()
        from_date = cleaned_data.get("from_date")
        to_date = cleaned_data.get("to_date")
        if from_date and to_date:
            if from_date > to_date:
                raise forms.ValidationError("Ngày bắt đầu không được lớn hơn ngày kết thúc.")
        return cleaned_data
