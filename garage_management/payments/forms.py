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
        widget=forms.NumberInput(attrs={"class": "form-control", "min": 1, "step": 1}),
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


class CustomerDepositForm(forms.Form):
    """Form khách hàng đặt cọc trước ~30% bằng chuyển khoản."""

    amount = forms.DecimalField(
        label="Số tiền đặt cọc chuyển khoản (VND)",
        max_digits=18,
        decimal_places=0,
        min_value=1,
        widget=forms.NumberInput(attrs={"class": "form-control form-control-lg fw-bold text-primary", "min": 1, "step": 1}),
    )
    note = forms.CharField(
        label="Nội dung / Mã tham chiếu chuyển khoản",
        max_length=255,
        required=False,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "VD: COC RO-2026-0001 - Mã GD ngân hàng...",
            }
        ),
    )
    request_key = forms.CharField(
        widget=forms.HiddenInput,
        required=False,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.data.get("request_key"):
            self.fields["request_key"].initial = uuid.uuid4().hex

    def clean_request_key(self):
        key = self.cleaned_data.get("request_key")
        if not key:
            key = uuid.uuid4().hex
        return key

