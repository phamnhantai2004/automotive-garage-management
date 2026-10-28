"""
quotations/forms.py – Forms cho báo giá.
"""

from django import forms

from .models import Quotation, QuotationLine


class QuotationForm(forms.Form):
    """Form tạo báo giá."""
    kind = forms.ChoiceField(
        choices=Quotation.KIND_CHOICES,
        label="Loại báo giá",
        widget=forms.Select(attrs={"class": "form-select"}),
    )


class QuotationLineForm(forms.ModelForm):
    """Form thêm dòng vào báo giá."""
    from catalog.models import CatalogItem

    class Meta:
        model = QuotationLine
        fields = ["catalog_item", "quantity", "unit_price"]
        widgets = {
            "catalog_item": forms.Select(attrs={"class": "form-select"}),
            "quantity": forms.NumberInput(attrs={"class": "form-control", "min": 1}),
            "unit_price": forms.NumberInput(attrs={"class": "form-control", "min": 0, "step": 1000}),
        }
        labels = {
            "catalog_item": "Dịch vụ / Phụ tùng",
            "quantity": "Số lượng",
            "unit_price": "Đơn giá (VND)",
        }
