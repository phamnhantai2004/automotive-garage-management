"""
payments/pdf_invoice.py – Tạo file Hóa đơn Dịch vụ & Bàn giao dạng PDF hỗ trợ đầy đủ tiếng Việt.
"""

from decimal import Decimal
import io
import os

from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

_FONT_REGISTERED = False
_FONT_REGULAR = "Helvetica"
_FONT_BOLD = "Helvetica-Bold"


def _ensure_unicode_fonts():
    """Đăng ký font TTF hỗ trợ tiếng Việt (ưu tiên font hệ thống Windows/Linux)."""
    global _FONT_REGISTERED, _FONT_REGULAR, _FONT_BOLD
    if _FONT_REGISTERED:
        return _FONT_REGULAR, _FONT_BOLD

    candidates = [
        ("GaraArial", r"C:\Windows\Fonts\arial.ttf", "GaraArialBold", r"C:\Windows\Fonts\arialbd.ttf"),
        ("GaraTahoma", r"C:\Windows\Fonts\tahoma.ttf", "GaraTahomaBold", r"C:\Windows\Fonts\tahomabd.ttf"),
        ("GaraSegoe", r"C:\Windows\Fonts\segoeui.ttf", "GaraSegoeBold", r"C:\Windows\Fonts\segoeuib.ttf"),
        ("GaraDejaVu", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "GaraDejaVuBold", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ]
    for reg_name, reg_path, bold_name, bold_path in candidates:
        if os.path.exists(reg_path):
            try:
                pdfmetrics.registerFont(TTFont(reg_name, reg_path))
                _FONT_REGULAR = reg_name
                if os.path.exists(bold_path):
                    pdfmetrics.registerFont(TTFont(bold_name, bold_path))
                    _FONT_BOLD = bold_name
                else:
                    _FONT_BOLD = reg_name
                break
            except Exception:
                continue

    _FONT_REGISTERED = True
    return _FONT_REGULAR, _FONT_BOLD


def _fmt_vnd(value) -> str:
    try:
        amount = int(Decimal(str(value or 0)))
    except Exception:
        amount = 0
    return f"{amount:,}".replace(",", ".") + " đ"


def generate_invoice_pdf(order, handover=None):
    """
    Sinh hóa đơn quyết toán dịch vụ dạng PDF cho phiếu sửa chữa `order`.
    Trả về tuple (filename, pdf_bytes).
    """
    from payments.models import Payment
    from payments.services import _calc_total_due, _calc_total_paid
    from quotations.models import Quotation, QuotationLine

    font_reg, font_bold = _ensure_unicode_fonts()

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=f"Hóa đơn dịch vụ {order.code}",
        author="GaraManager",
    )

    primary = colors.HexColor("#0099CC")
    primary_deep = colors.HexColor("#005577")
    light_bg = colors.HexColor("#f0f9ff")
    border_col = colors.HexColor("#cbd5e1")
    text_dark = colors.HexColor("#0f172a")
    text_muted = colors.HexColor("#475569")
    success_col = colors.HexColor("#047857")

    styles = getSampleStyleSheet()
    s_title = ParagraphStyle(
        "InvTitle", parent=styles["Normal"], fontName=font_bold, fontSize=16,
        leading=20, textColor=colors.white, alignment=TA_LEFT,
    )
    s_sub = ParagraphStyle(
        "InvSub", parent=styles["Normal"], fontName=font_reg, fontSize=9,
        leading=13, textColor=colors.HexColor("#e0f2fe"), alignment=TA_LEFT,
    )
    s_code = ParagraphStyle(
        "InvCode", parent=styles["Normal"], fontName=font_bold, fontSize=11,
        leading=15, textColor=colors.white, alignment=TA_RIGHT,
    )
    s_h2 = ParagraphStyle(
        "InvH2", parent=styles["Normal"], fontName=font_bold, fontSize=11,
        leading=15, textColor=primary_deep, spaceBefore=8, spaceAfter=4,
    )
    s_normal = ParagraphStyle(
        "InvNorm", parent=styles["Normal"], fontName=font_reg, fontSize=9,
        leading=13, textColor=text_dark,
    )
    s_bold = ParagraphStyle(
        "InvBold", parent=styles["Normal"], fontName=font_bold, fontSize=9,
        leading=13, textColor=text_dark,
    )
    s_right = ParagraphStyle(
        "InvRight", parent=s_normal, alignment=TA_RIGHT,
    )
    s_right_bold = ParagraphStyle(
        "InvRightBold", parent=s_bold, alignment=TA_RIGHT,
    )
    s_center = ParagraphStyle(
        "InvCenter", parent=s_normal, alignment=TA_CENTER,
    )
    s_th = ParagraphStyle(
        "InvTH", parent=styles["Normal"], fontName=font_bold, fontSize=8.5,
        leading=11, textColor=colors.white, alignment=TA_LEFT,
    )
    s_th_right = ParagraphStyle("InvTHR", parent=s_th, alignment=TA_RIGHT)
    s_th_center = ParagraphStyle("InvTHC", parent=s_th, alignment=TA_CENTER)
    s_footer = ParagraphStyle(
        "InvFooter", parent=styles["Normal"], fontName=font_reg, fontSize=8,
        leading=11, textColor=text_muted, alignment=TA_CENTER,
    )

    delivered_dt = (
        timezone.localtime(handover.delivered_at)
        if handover and getattr(handover, "delivered_at", None)
        else timezone.localtime(timezone.now())
    )
    recipient_name = (
        handover.recipient_name
        if handover and getattr(handover, "recipient_name", "")
        else (order.customer.full_name if order.customer else "")
    )
    customer_email = (
        order.customer.user.email
        if order.customer and getattr(order.customer, "user", None)
        else "—"
    )

    elements = []

    # 1. Header Banner
    header_table = Table(
        [[
            Paragraph(
                "<b>GARAMANAGER</b><br/>HÓA ĐƠN DỊCH VỤ &amp; QUYẾT TOÁN SỬA CHỮA Ô TÔ",
                s_title,
            ),
            Paragraph(
                f"Mã phiếu: <b>{order.code}</b><br/>Ngày giao: {delivered_dt.strftime('%d/%m/%Y %H:%M')}",
                s_code,
            ),
        ]],
        colWidths=[118 * mm, 60 * mm],
    )
    header_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), primary),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))
    elements.append(header_table)
    elements.append(Spacer(1, 5 * mm))

    # 2. Thông tin Khách hàng & Phương tiện
    vehicle = order.vehicle
    info_data = [
        [
            Paragraph("<b>Khách hàng:</b>", s_bold),
            Paragraph(f"{order.customer.full_name if order.customer else '—'}", s_normal),
            Paragraph("<b>Biển số xe:</b>", s_bold),
            Paragraph(f"<b>{vehicle.plate_normalized}</b>", s_bold),
        ],
        [
            Paragraph("<b>Điện thoại:</b>", s_bold),
            Paragraph(f"{order.customer.phone if order.customer else '—'}", s_normal),
            Paragraph("<b>Phương tiện:</b>", s_bold),
            Paragraph(f"{vehicle.brand} {vehicle.model} ({vehicle.manufacture_year})", s_normal),
        ],
        [
            Paragraph("<b>Email:</b>", s_bold),
            Paragraph(customer_email, s_normal),
            Paragraph("<b>Số km tiếp nhận:</b>", s_bold),
            Paragraph(f"{(order.received_odometer or 0):,}".replace(",", ".") + " km", s_normal),
        ],
        [
            Paragraph("<b>Người nhận xe:</b>", s_bold),
            Paragraph(recipient_name, s_normal),
            Paragraph("<b>Trạng thái:</b>", s_bold),
            Paragraph("Đã bàn giao xe (Hoàn tất)", s_bold),
        ],
    ]
    info_table = Table(info_data, colWidths=[30 * mm, 59 * mm, 32 * mm, 57 * mm])
    info_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), light_bg),
        ("BOX", (0, 0), (-1, -1), 0.75, border_col),
        ("INNERGRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#e2e8f0")),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    elements.append(info_table)
    elements.append(Spacer(1, 4 * mm))

    # 3. Bảng chi tiết Dịch vụ & Phụ tùng đã thực hiện
    elements.append(Paragraph("1. Chi tiết dịch vụ &amp; phụ tùng đã thực hiện", s_h2))
    accepted_lines = (
        QuotationLine.objects
        .filter(
            quotation__order=order,
            quotation__status=Quotation.STATUS_ACCEPTED,
            is_accepted=True,
        )
        .select_related("quotation")
        .order_by("id")
    )

    line_rows = [[
        Paragraph("STT", s_th_center),
        Paragraph("Mã", s_th),
        Paragraph("Tên dịch vụ / phụ tùng", s_th),
        Paragraph("SL", s_th_center),
        Paragraph("Đơn giá", s_th_right),
        Paragraph("Thành tiền", s_th_right),
    ]]
    for idx, line in enumerate(accepted_lines, start=1):
        line_total = (line.quantity or 0) * (line.unit_price or 0)
        line_rows.append([
            Paragraph(str(idx), s_center),
            Paragraph(line.code_snapshot or "—", s_normal),
            Paragraph(line.name_snapshot or "—", s_normal),
            Paragraph(f"{line.quantity} {line.unit_snapshot or ''}".strip(), s_center),
            Paragraph(_fmt_vnd(line.unit_price), s_right),
            Paragraph(_fmt_vnd(line_total), s_right_bold),
        ])
    if len(line_rows) == 1:
        line_rows.append([
            Paragraph("—", s_center),
            Paragraph("—", s_normal),
            Paragraph("Không có hạng mục chi tiết", s_normal),
            Paragraph("0", s_center),
            Paragraph("0 đ", s_right),
            Paragraph("0 đ", s_right),
        ])

    lines_table = Table(line_rows, colWidths=[11 * mm, 27 * mm, 70 * mm, 18 * mm, 25 * mm, 27 * mm], repeatRows=1)
    lines_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), primary),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
        ("BOX", (0, 0), (-1, -1), 0.75, border_col),
        ("INNERGRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#e2e8f0")),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    elements.append(lines_table)
    elements.append(Spacer(1, 4 * mm))

    # 4. Lịch sử thanh toán & Đặt cọc đã xác nhận
    confirmed_payments = (
        order.payments
        .filter(status=Payment.STATUS_CONFIRMED)
        .order_by("paid_at")
    )
    if confirmed_payments.exists():
        elements.append(Paragraph("2. Chi tiết các khoản thanh toán &amp; đặt cọc", s_h2))
        pay_rows = [[
            Paragraph("STT", s_th_center),
            Paragraph("Loại khoản thu", s_th),
            Paragraph("Phương thức", s_th),
            Paragraph("Thời điểm", s_th_center),
            Paragraph("Số tiền", s_th_right),
        ]]
        for idx, p in enumerate(confirmed_payments, start=1):
            pay_rows.append([
                Paragraph(str(idx), s_center),
                Paragraph(p.get_payment_type_display(), s_normal),
                Paragraph(p.get_method_display(), s_normal),
                Paragraph(timezone.localtime(p.paid_at).strftime("%d/%m/%Y %H:%M"), s_center),
                Paragraph(_fmt_vnd(p.amount), s_right_bold),
            ])
        pay_table = Table(pay_rows, colWidths=[12 * mm, 58 * mm, 36 * mm, 38 * mm, 34 * mm], repeatRows=1)
        pay_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), primary_deep),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("BOX", (0, 0), (-1, -1), 0.75, border_col),
            ("INNERGRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#e2e8f0")),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]))
        elements.append(pay_table)
        elements.append(Spacer(1, 4 * mm))

    # 5. Tổng kết tài chính
    total_due = _calc_total_due(order)
    total_paid = _calc_total_paid(order)
    remaining = max(total_due - total_paid, Decimal(0))

    summary_table = Table(
        [
            [Paragraph("<b>Tổng cộng hóa đơn dịch vụ:</b>", s_bold), Paragraph(_fmt_vnd(total_due), s_right_bold)],
            [Paragraph("<b>Tổng đã thanh toán (gồm đặt cọc):</b>", s_bold), Paragraph(_fmt_vnd(total_paid), ParagraphStyle("SumPaid", parent=s_right_bold, textColor=success_col))],
            [Paragraph("<b>Còn lại phải thu:</b>", s_bold), Paragraph(_fmt_vnd(remaining) + (" (ĐÃ QUYẾT TOÁN)" if remaining == 0 else ""), s_right_bold)],
        ],
        colWidths=[118 * mm, 60 * mm],
    )
    summary_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), light_bg),
        ("BOX", (0, 0), (-1, -1), 1.0, primary),
        ("INNERGRID", (0, 0), (-1, -1), 0.35, border_col),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    elements.append(summary_table)

    # 6. Mốc bảo dưỡng định kỳ kế tiếp
    if getattr(vehicle, "next_service_odometer", None) or getattr(vehicle, "next_service_date", None):
        elements.append(Spacer(1, 4 * mm))
        parts = []
        if vehicle.next_service_odometer:
            parts.append(f"tại <b>{vehicle.next_service_odometer:,} km</b>".replace(",", "."))
        if vehicle.next_service_date:
            parts.append(f"hoặc ngày <b>{vehicle.next_service_date.strftime('%d/%m/%Y')}</b>")
        maint_text = (
            f"<b>Khuyến nghị bảo dưỡng định kỳ kế tiếp:</b> {' '.join(parts)}. "
            "Quý khách vui lòng đặt lịch trước trên hệ thống GaraManager để được phục vụ ưu tiên."
        )
        maint_table = Table([[Paragraph(maint_text, s_normal)]], colWidths=[178 * mm])
        maint_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#ecfdf5")),
            ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#10b981")),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        elements.append(maint_table)

    elements.append(Spacer(1, 8 * mm))
    elements.append(
        Paragraph(
            "Cảm ơn Quý khách đã tin tưởng sử dụng dịch vụ tại GaraManager! Hotline hỗ trợ: 1900 6868.<br/>"
            "(Đây là hóa đơn dịch vụ điện tử được gửi tự động sau khi hoàn tất bàn giao xe.)",
            s_footer,
        )
    )

    doc.build(elements)
    pdf_bytes = buffer.getvalue()
    buffer.close()

    filename = f"HoaDon_{order.code}_{vehicle.plate_normalized}.pdf"
    return filename, pdf_bytes
