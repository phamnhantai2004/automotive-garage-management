"""
core/templatetags/currency_tags.py – Bộ lọc định dạng tiền tệ VND và tiện ích template.
"""

from decimal import Decimal, InvalidOperation
from django import template

register = template.Library()


@register.filter(name="get_item")
def get_item(dictionary, key):
    """Truy cập dict trong template: {{ my_dict|get_item:key }}"""
    if not dictionary:
        return None
    return dictionary.get(key) or dictionary.get(str(key)) or dictionary.get(int(key) if str(key).isdigit() else key)


@register.filter(name="vnd")
def format_vnd(value):
    """
    Định dạng số sang chuẩn tiền tệ Việt Nam có dấu chấm phân cách hàng nghìn.
    Ví dụ: 2020000 -> '2.020.000', 1413999 -> '1.413.999'
    """
    if value is None or value == "":
        return "0"
    try:
        num = Decimal(str(value))
        rounded = int(num.quantize(Decimal("1")))
        return f"{rounded:,}".replace(",", ".")
    except (InvalidOperation, ValueError, TypeError):
        return str(value)

