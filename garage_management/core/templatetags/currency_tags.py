"""
core/templatetags/currency_tags.py – Bộ lọc định dạng tiền tệ VND (dấu chấm phân cách hàng nghìn)
giúp hiển thị giá tiền dễ nhìn, rõ ràng trên toàn hệ thống.
"""

from decimal import Decimal, InvalidOperation
from django import template

register = template.Library()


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

