"""
payments/forms.py – Forms cho thanh toán và bàn giao.
"""

import uuid

from django import forms

from .models import Payment


class PaymentForm(forms.Form):
    """Form thu tiền (US-19)."""

    amount = forms.DecimalField(
        label="Số tiền (VND)",
        max_digits=18,
        decimal_places=0,
        min_value=1,
        widget=forms.NumberInput(attrs={"class": "form-control", "min": 1, "step": 1000}),
    )
    method = forms.ChoiceField(
        label="Phương thức",
        choices=Payment.METHOD_CHOICES,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    request_key = forms.CharField(
        widget=forms.HiddenInput,
        required=False,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Sinh request_key mới nếu chưa có (chống lặp POST)
        if not self.data.get("request_key"):
            self.fields["request_key"].initial = uuid.uuid4().hex

    def clean_request_key(self):
        key = self.cleaned_data.get("request_key")
        if not key:
            key = uuid.uuid4().hex
        return key


class HandoverForm(forms.Form):
    """Form bàn giao xe (US-20)."""

    recipient_name = forms.CharField(
        label="Tên người nhận xe",
        max_length=100,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    notes = forms.CharField(
        label="Ghi chú bàn giao",
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2}),
    )
