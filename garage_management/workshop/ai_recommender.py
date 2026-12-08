"""
workshop/ai_recommender.py – Gợi ý tự động Dịch vụ & Phụ tùng từ kết quả kiểm tra (UC-11).

Kiến trúc Hybrid (Phương án C):
1. Ưu tiên gọi Google Gemini API nếu có cấu hình GEMINI_API_KEY.
2. Tự động fallback về Rule-Based Diagnostic Engine tiếng Việt nếu chưa có API key,
   mất mạng, timeout hoặc phản hồi AI không hợp lệ.
"""

import json
import logging
import re
import unicodedata
import urllib.error
import urllib.request

from django.conf import settings

logger = logging.getLogger(__name__)


def _normalize_vi(text: str) -> str:
    """Chuẩn hóa tiếng Việt về chữ thường không dấu để khớp từ khóa ổn định."""
    if not text:
        return ""
    text = text.replace("đ", "d").replace("Đ", "d")
    normalized = unicodedata.normalize("NFKD", text)
    ascii_text = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    ascii_text = ascii_text.lower()
    ascii_text = re.sub(r"[^a-z0-9\s\-]", " ", ascii_text)
    return re.sub(r"\s+", " ", ascii_text).strip()


# Bộ luật kỹ thuật ánh xạ nhóm lỗi -> danh sách (code, quantity, is_mandatory, reason)
DIAGNOSTIC_RULES = [
    {
        "group": "Hệ thống phanh",
        "keywords": [
            "phanh", "thang", "ma phanh", "bo thang", "dia phanh", "dau phanh",
            "phanh keu", "phanh rit", "phanh mon", "dap phanh sau", "phanh kem",
        ],
        "items": [
            ("SVC-BRAKE", 1, True, "Vệ sinh & bảo dưỡng hệ thống phanh 4 bánh"),
            ("PRT-PAD-FRONT", 1, True, "Thay bộ má phanh trước bị mòn"),
            ("PRT-PAD-REAR", 1, False, "Kiểm tra/thay bộ má phanh sau nếu mòn"),
            ("PRT-BRAKE-FLUID", 1, True, "Thay bổ sung dầu phanh DOT 4"),
            ("SVC-BRAKE-LATHE", 1, False, "Láng đĩa phanh nếu bề mặt đĩa bị xước/gờ"),
            ("PRT-DISC-FRONT", 1, False, "Thay đĩa phanh trước nếu mòn dưới giới hạn"),
        ],
    },
    {
        "group": "Nhớt động cơ & Lọc nhớt",
        "keywords": [
            "nhot", "thay nhot", "dau may", "dau dong co", "loc nhot", "loc dau",
            "nhot den", "hao nhot", "den ky thay dau", "bao duong 5000", "5.000", "5k",
        ],
        "items": [
            ("SVC-OIL", 1, True, "Thay nhớt động cơ và lọc nhớt"),
            ("PRT-OIL-CASTROL", 1, True, "Nhớt động cơ Castrol Magnatec 5W-30"),
            ("PRT-FILTER-OIL", 1, True, "Thay lọc dầu nhớt động cơ mới"),
            ("SVC-MAINT-5K", 1, False, "Gói bảo dưỡng định kỳ cấp nhỏ"),
        ],
    },
    {
        "group": "Bảo dưỡng định kỳ cấp trung / lớn",
        "keywords": [
            "bao duong 20", "20.000", "20k", "30.000", "30k",
            "bao duong 40", "40.000", "40k", "80.000", "cap lon", "cap trung",
        ],
        "items": [
            ("SVC-MAINT-20K", 1, True, "Gói bảo dưỡng định kỳ cấp trung"),
            ("SVC-MAINT-40K", 1, False, "Gói bảo dưỡng định kỳ cấp lớn (nếu đạt mốc 40.000+ km)"),
            ("PRT-OIL-TOTAL", 1, True, "Nhớt tổng hợp toàn phần cho kỳ bảo dưỡng"),
            ("PRT-FILTER-OIL", 1, True, "Thay lọc nhớt định kỳ"),
            ("PRT-FILTER-AIR", 1, False, "Thay lọc gió động cơ định kỳ"),
            ("PRT-FILTER-AC", 1, False, "Thay lọc gió điều hòa định kỳ"),
        ],
    },
    {
        "group": "Hệ thống đánh lửa & Nhiên liệu",
        "keywords": [
            "bugi", "bo may", "rung giat", "hut ga", "mobin", "bo bin", "bo-bin",
            "danh lua", "kim phun", "buong dot", "co ga", "loc xang", "hao xang",
            "chet may", "garanti", "khong deu",
        ],
        "items": [
            ("SVC-DIAG", 1, True, "Quét lỗi ECU xác định xy-lanh bỏ máy / đánh lửa"),
            ("SVC-SPARK", 1, True, "Công kiểm tra và thay bộ bugi đánh lửa"),
            ("PRT-SPARK-IRIDIUM", 4, True, "Thay bộ 4 bugi Iridium đánh lửa"),
            ("PRT-COIL-IGN", 1, False, "Thay bô-bin (mobin) đánh lửa nếu đánh lửa yếu"),
            ("SVC-INJECTOR", 1, False, "Vệ sinh kim phun & buồng đốt khắc phục rung giật"),
            ("PRT-INJ-CLEANER", 1, False, "Dung dịch súc rửa kim phun 3M"),
            ("SVC-THROTTLE", 1, False, "Vệ sinh cổ ga & van không tải"),
            ("PRT-FILTER-FUEL", 1, False, "Thay lọc nhiên liệu nếu tắc nghẽn"),
        ],
    },
    {
        "group": "Hệ thống làm mát / Quá nhiệt",
        "keywords": [
            "qua nhiet", "nong may", "soi nuoc", "nuoc lam mat", "ket nuoc",
            "hao nuoc", "bom nuoc", "van hang nhiet", "ro ri nuoc", "kim nhiet",
        ],
        "items": [
            ("SVC-COOLANT", 1, True, "Súc rửa hệ thống & thay nước làm mát động cơ"),
            ("PRT-COOLANT", 1, True, "Nước làm mát động cơ (Can 4L)"),
            ("PRT-THERMOSTAT", 1, True, "Thay van hằng nhiệt nếu kẹt gây quá nhiệt"),
            ("PRT-WATER-PUMP", 1, False, "Thay bơm nước làm mát nếu rò rỉ hoặc yếu bơm"),
        ],
    },
    {
        "group": "Dây curoa & Bi tăng",
        "keywords": [
            "curoa", "day dai", "bi tang", "bi ty", "rit day", "nut day", "keu rit",
        ],
        "items": [
            ("SVC-BELT", 1, True, "Công thay dây curoa tổng & kiểm tra bi tăng/tỳ"),
            ("PRT-BELT", 1, True, "Thay dây curoa tổng động cơ mới"),
            ("PRT-TENSIONER", 1, False, "Thay cụm bi tăng dây curoa nếu rơ/kêu"),
        ],
    },
    {
        "group": "Hệ thống điện, Ắc quy, Đề & ECU",
        "keywords": [
            "ac quy", "binh dien", "binh yeu", "de khong no", "kho de", "cu de",
            "may phat", "check engine", "den bao loi", "ecu", "ro le", "ro-le", "he thong dien",
        ],
        "items": [
            ("SVC-DIAG", 1, True, "Chẩn đoán lỗi ECU & kiểm tra hệ thống điện"),
            ("PRT-BATTERY-GS", 1, True, "Thay bình ắc quy 12V-60Ah nếu điện áp yếu"),
            ("SVC-ALT-STARTER", 1, False, "Bảo dưỡng máy phát điện / củ đề khởi động"),
            ("PRT-FUSE-RELAY", 1, False, "Thay rơ-le điện 12V-40A nếu chập chờn"),
        ],
    },
    {
        "group": "Hệ thống điều hòa / Máy lạnh",
        "keywords": [
            "dieu hoa", "may lanh", "khong mat", "kem lanh", "nong cabin",
            "mui hoi", "ga lanh", "dan lanh", "loc gio dieu hoa",
        ],
        "items": [
            ("SVC-AC", 1, True, "Vệ sinh & nạp ga hệ thống điều hòa"),
            ("PRT-GAS-R134A", 1, True, "Bổ sung ga lạnh điều hòa R134a"),
            ("PRT-FILTER-AC", 1, False, "Thay lọc gió điều hòa than hoạt tính khử mùi"),
            ("SVC-AC-DEEP", 1, False, "Nội soi vệ sinh dàn lạnh & khử mùi Ozone"),
        ],
    },
    {
        "group": "Hệ thống treo, Gầm & Lái",
        "keywords": [
            "giam xoc", "phuoc", "xoc cung", "chay dau phuoc", "gam keu", "loc coc",
            "ro tuyn", "ro-tuyn", "cang a", "lech lai", "rung vo lang", "moay o",
            "bac dan", "bi banh", "lop mon", "can chinh", "dao lop",
        ],
        "items": [
            ("SVC-SUSP", 1, True, "Công thay giảm xóc trước/sau"),
            ("PRT-SHOCK-FRONT", 2, True, "Cặp giảm xóc trước KYB"),
            ("SVC-ROTIN", 1, False, "Công thay rô-tuyn lái / cân bằng / càng A"),
            ("PRT-TIE-ROD", 2, False, "Rô-tuyn lái ngoài / cân bằng"),
            ("PRT-WHEEL-BEARING", 1, False, "Thay bi moay-ơ (bạc đạn bánh xe) nếu ù"),
            ("SVC-ALIGN", 1, False, "Cân chỉnh góc đặt bánh xe & độ chụm"),
            ("SVC-TIRE-BAL", 1, False, "Đảo lốp & cân bằng động 4 bánh"),
        ],
    },
    {
        "group": "Hộp số tự động",
        "keywords": [
            "hop so", "sang so giat", "tre so", "dau hop so", "atf", "giat so",
        ],
        "items": [
            ("SVC-ATF", 1, True, "Thay dầu hộp số tự động tuần hoàn"),
            ("PRT-ATF-WS", 1, True, "Dầu hộp số tự động ATF WS (Can 4L)"),
        ],
    },
    {
        "group": "Đèn chiếu sáng & Gạt mưa",
        "keywords": [
            "den pha", "bong den", "den toi", "chay den", "gat mua", "kinh mo",
        ],
        "items": [
            ("PRT-BULB-LED", 1, False, "Thay cặp bóng đèn pha LED tăng sáng"),
            ("PRT-WIPER", 1, False, "Thay cặp cần gạt mưa Silicone"),
        ],
    },
    {
        "group": "Lọc gió & Vệ sinh chăm sóc xe",
        "keywords": [
            "loc gio dong co", "khoang may ban", "rua xe", "don noi that", "ve sinh khoang",
        ],
        "items": [
            ("PRT-FILTER-AIR", 1, False, "Thay lọc gió động cơ"),
            ("SVC-ENG-WASH", 1, False, "Vệ sinh & dưỡng khoang động cơ chuyên sâu"),
            ("SVC-WASH", 1, False, "Rửa xe bọt tuyết & dọn nội thất"),
        ],
    },
]


def _rule_based_suggest(combined_text: str, catalog_by_code: dict) -> dict:
    """Phân tích bằng bộ luật tiếng Việt + khớp tên hạng mục trực tiếp."""
    norm_text = _normalize_vi(combined_text)
    if not norm_text:
        return {
            "source": "rule_based",
            "source_label": "Phân tích kỹ thuật tự động",
            "summary": "Chưa có nội dung chẩn đoán để phân tích.",
            "matched_groups": [],
            "suggestions": [],
        }

    picked = {}
    matched_groups = []

    for rule in DIAGNOSTIC_RULES:
        matched_kw = [kw for kw in rule["keywords"] if _normalize_vi(kw) in norm_text]
        if not matched_kw:
            continue
        matched_groups.append(rule["group"])
        for code, qty, is_mandatory, reason in rule["items"]:
            item = catalog_by_code.get(code)
            if not item:
                continue
            existing = picked.get(code)
            if existing:
                existing["is_mandatory"] = existing["is_mandatory"] or is_mandatory
                existing["quantity"] = max(existing["quantity"], qty)
            else:
                picked[code] = {
                    "catalog_item_id": item.pk,
                    "code": item.code,
                    "name": item.name,
                    "kind": item.kind,
                    "kind_display": item.get_kind_display(),
                    "unit": item.unit,
                    "reference_price": int(item.reference_price),
                    "quantity": qty,
                    "is_mandatory": is_mandatory,
                    "reason": reason,
                    "group": rule["group"],
                }

    # Bổ sung: khớp trực tiếp theo từ khóa tên sản phẩm nếu chưa khớp nhóm nào
    if not picked:
        tokens = {t for t in norm_text.split() if len(t) >= 3}
        for code, item in catalog_by_code.items():
            item_tokens = {t for t in _normalize_vi(item.name).split() if len(t) >= 3}
            overlap = tokens & item_tokens
            if len(overlap) >= 2:
                picked[code] = {
                    "catalog_item_id": item.pk,
                    "code": item.code,
                    "name": item.name,
                    "kind": item.kind,
                    "kind_display": item.get_kind_display(),
                    "unit": item.unit,
                    "reference_price": int(item.reference_price),
                    "quantity": 1,
                    "is_mandatory": item.is_mandatory,
                    "reason": f"Khớp trực tiếp với mô tả kiểm tra ({', '.join(sorted(overlap)[:3])})",
                    "group": "Khớp từ khóa danh mục",
                }

    suggestions = sorted(
        picked.values(),
        key=lambda x: (not x["is_mandatory"], x["kind"] != "SERVICE", x["name"]),
    )
    if matched_groups:
        summary = f"Phát hiện liên quan đến: {', '.join(matched_groups)}."
    elif suggestions:
        summary = "Tìm thấy các hạng mục khớp trực tiếp từ mô tả kỹ thuật."
    else:
        summary = "Chưa nhận diện được nhóm lỗi cụ thể. KTV có thể ghi rõ bộ phận hỏng (vd: phanh, nhớt, bugi, điều hòa, làm mát...) hoặc chọn thủ công bên phải."

    return {
        "source": "rule_based",
        "source_label": "Phân tích kỹ thuật tự động",
        "summary": summary,
        "matched_groups": matched_groups,
        "suggestions": suggestions,
    }


def _call_gemini_api(
    symptoms: str,
    findings: str,
    recommendations: str,
    vehicle_info: str,
    odometer,
    catalog_by_code: dict,
) -> dict:
    """Gọi Google Gemini REST API trả về JSON gợi ý các mã CatalogItem phù hợp."""
    api_key = getattr(settings, "GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Chưa cấu hình GEMINI_API_KEY")

    model = getattr(settings, "GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
    catalog_lines = [
        f"- {item.code} | {item.kind} | {item.name} | ĐVT: {item.unit} | Mặc định bắt buộc: {item.is_mandatory}"
        for item in catalog_by_code.values()
    ]

    prompt = (
        "Bạn là cố vấn kỹ thuật ô tô cao cấp tại gara sửa chữa.\n"
        "Dựa trên thông tin xe và kết quả kiểm tra của kỹ thuật viên bên dưới, hãy chọn ra các hạng mục "
        "Dịch vụ (SERVICE) và Phụ tùng (PART) PHÙ HỢP NHẤT CHỈ TỪ DANH MỤC CÓ SẴN.\n\n"
        f"Thông tin xe: {vehicle_info or 'Không rõ'} | Số km: {odometer or 'Không rõ'}\n"
        f"Triệu chứng khách mô tả: {symptoms}\n"
        f"Phát hiện khi kiểm tra: {findings}\n"
        f"Đề xuất sửa chữa của KTV: {recommendations}\n\n"
        "DANH MỤC DỊCH VỤ & PHỤ TÙNG CÓ SẴN:\n"
        + "\n".join(catalog_lines)
        + "\n\nYÊU CẦU TRẢ VỀ JSON HỢP LỆ (không kèm markdown) đúng cấu trúc:\n"
        '{"summary": "Tóm tắt ngắn 1 câu các lỗi chính bằng tiếng Việt", '
        '"suggestions": [{"code": "MÃ_TRONG_DANH_MỤC", "quantity": 1, "is_mandatory": true, "reason": "Lý do ngắn gọn bằng tiếng Việt"}]}\n'
        "Quy tắc:\n"
        "- Chỉ dùng đúng mã code có trong danh mục trên.\n"
        "- Lỗi an toàn/hỏng hóc chính đặt is_mandatory=true; mục vệ sinh/khuyến nghị thêm đặt is_mandatory=false.\n"
        "- Chọn số lượng hợp lý (vd: 4 bugi, 2 giảm xóc, 1 can nhớt).\n"
        "- Chỉ gợi ý từ 2 đến 8 hạng mục thực sự liên quan nhất."
    )

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent?key={api_key}"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.2,
            "responseMimeType": "application/json",
        },
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    with urllib.request.urlopen(req, timeout=12) as resp:
        body = json.loads(resp.read().decode("utf-8"))

    candidates = body.get("candidates") or []
    if not candidates:
        raise ValueError("Gemini không trả về kết quả")

    raw_text = (
        candidates[0]
        .get("content", {})
        .get("parts", [{}])[0]
        .get("text", "")
        .strip()
    )
    # Gỡ markdown code fence nếu có
    raw_text = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text, flags=re.IGNORECASE | re.DOTALL).strip()
    parsed = json.loads(raw_text)

    suggestions = []
    seen_codes = set()
    for entry in parsed.get("suggestions") or []:
        code = str(entry.get("code") or "").strip().upper()
        item = catalog_by_code.get(code)
        if not item or code in seen_codes:
            continue
        seen_codes.add(code)
        try:
            qty = max(1, int(entry.get("quantity", 1)))
        except (TypeError, ValueError):
            qty = 1
        suggestions.append({
            "catalog_item_id": item.pk,
            "code": item.code,
            "name": item.name,
            "kind": item.kind,
            "kind_display": item.get_kind_display(),
            "unit": item.unit,
            "reference_price": int(item.reference_price),
            "quantity": qty,
            "is_mandatory": bool(entry.get("is_mandatory", item.is_mandatory)),
            "reason": str(entry.get("reason") or "Phù hợp với kết quả chẩn đoán kỹ thuật").strip()[:180],
            "group": "Đề xuất bởi AI Gemini",
        })

    if not suggestions:
        raise ValueError("AI không khớp được mã danh mục hợp lệ nào")

    suggestions.sort(key=lambda x: (not x["is_mandatory"], x["kind"] != "SERVICE", x["name"]))
    return {
        "source": "gemini",
        "source_label": f"AI Gemini ({model})",
        "summary": str(parsed.get("summary") or "AI đã phân tích kết quả chẩn đoán và đề xuất các hạng mục phù hợp.").strip(),
        "matched_groups": ["AI Gemini"],
        "suggestions": suggestions,
    }


def suggest_items_from_inspection(
    *,
    symptoms: str = "",
    findings: str = "",
    recommendations: str = "",
    vehicle_info: str = "",
    odometer=None,
    catalog_items=None,
) -> dict:
    """
    Điểm vào chính (Hybrid AI + Fallback Rule-Based):
    - Thử gọi Gemini API nếu có GEMINI_API_KEY.
    - Nếu không có key hoặc gọi API lỗi -> tự động fallback về bộ luật nội bộ.
    """
    from catalog.models import CatalogItem

    if catalog_items is None:
        catalog_items = CatalogItem.objects.filter(is_active=True).order_by("kind", "-is_mandatory", "name")

    catalog_by_code = {item.code.upper(): item for item in catalog_items}
    combined_text = " ".join(part for part in (symptoms, findings, recommendations) if part).strip()

    if not combined_text:
        return {
            "source": "rule_based",
            "source_label": "Phân tích kỹ thuật tự động",
            "summary": "Vui lòng nhập thông tin chẩn đoán (triệu chứng, phát hiện hoặc đề xuất) trước khi phân tích.",
            "matched_groups": [],
            "suggestions": [],
            "fallback_reason": "",
        }

    api_key = getattr(settings, "GEMINI_API_KEY", "").strip()
    if api_key:
        try:
            result = _call_gemini_api(
                symptoms=symptoms,
                findings=findings,
                recommendations=recommendations,
                vehicle_info=vehicle_info,
                odometer=odometer,
                catalog_by_code=catalog_by_code,
            )
            result["fallback_reason"] = ""
            return result
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError, json.JSONDecodeError, RuntimeError) as exc:
            logger.warning("Gemini suggestion failed, falling back to rule-based engine: %s", exc)
            fallback = _rule_based_suggest(combined_text, catalog_by_code)
            fallback["fallback_reason"] = f"Đang dùng chế độ phân tích nội bộ (AI tạm gián đoạn: {exc})."
            return fallback

    fallback = _rule_based_suggest(combined_text, catalog_by_code)
    fallback["fallback_reason"] = ""
    return fallback
