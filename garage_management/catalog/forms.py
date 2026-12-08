"""
catalog/forms.py – Forms cho quản lý danh mục (US-06).
"""

from django import forms

from .models import CatalogItem


class CatalogItemForm(forms.ModelForm):
    """Form thêm / sửa danh mục dịch vụ hoặc phụ tùng."""

    class Meta:
        model = CatalogItem
        fields = [
            "code", "kind", "name", "unit", "reference_price",
            "stock_quantity", "low_stock_threshold",
            "is_mandatory", "is_active",
        ]
        widgets = {
            "code": forms.TextInput(attrs={"class": "form-control", "placeholder": "SVC-001"}),
            "kind": forms.Select(attrs={"class": "form-select"}),
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "unit": forms.TextInput(attrs={"class": "form-control", "placeholder": "lần / cái / bộ"}),
            "reference_price": forms.NumberInput(attrs={"class": "form-control", "min": 0, "step": 1}),
            "stock_quantity": forms.NumberInput(attrs={"class": "form-control", "min": 0, "step": 1}),
            "low_stock_threshold": forms.NumberInput(attrs={"class": "form-control", "min": 0, "step": 1}),
            "is_mandatory": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }
        labels = {
            "code": "Mã danh mục",
            "kind": "Loại",
            "name": "Tên",
            "unit": "Đơn vị tính",
            "reference_price": "Giá tham khảo (VND)",
            "stock_quantity": "Số lượng tồn kho hiện tại (dành cho Phụ tùng)",
            "low_stock_threshold": "Ngưỡng cảnh báo tồn kho thấp",
            "is_mandatory": "Hạng mục bắt buộc phải làm",
            "is_active": "Đang sử dụng",
        }

    def clean_reference_price(self):
        price = self.cleaned_data.get("reference_price")
        if price is not None and price < 0:
            raise forms.ValidationError("Giá không được âm.")
        return price
