# HỆ THỐNG QUẢN LÝ DỊCH VỤ SỬA CHỮA & BẢO DƯỠNG Ô TÔ
## (GaraManager – Automotive Garage Management System)

[![Python](https://img.shields.io/badge/Python-3.13%20%7C%203.14-blue.svg)](https://www.python.org/)
[![Django](https://img.shields.io/badge/Django-6.0.9-green.svg)](https://www.djangoproject.com/)
[![MySQL](https://img.shields.io/badge/MySQL-8.0%20%7C%208.4%20InnoDB-orange.svg)](https://www.mysql.com/)
[![PDF](https://img.shields.io/badge/PDF%20Invoice-ReportLab-red.svg)](https://www.reportlab.com/)
[![Status](https://img.shields.io/badge/Status-Completed%20%26%20Verified-success.svg)]()

> Đồ án chuyên ngành Công nghệ Thông tin — Khoa CNTT, Trường Đại học Kiến trúc Đà Nẵng.  
> Ứng dụng web số hóa khép kín toàn bộ quy trình dịch vụ cho gara ô tô: **Đặt lịch → Tiếp nhận → Kiểm tra & Tự động đề xuất dịch vụ/phụ tùng → Báo giá & Duyệt chọn lọc → Đặt cọc 30% → Phân công & Sửa chữa hàng loạt → Nghiệm thu KCS → Quyết toán → Bàn giao xe gửi Hóa đơn PDF qua Email → Báo cáo doanh thu & Nhắc lịch bảo dưỡng định kỳ**.

---

## 1. TỔNG QUAN DỰ ÁN

| Thông tin | Chi tiết |
|---|---|
| **Tên đề tài** | Xây dựng hệ thống quản lý dịch vụ sửa chữa và bảo dưỡng ô tô |
| **Công nghệ nền tảng** | Python 3.13+/3.14, Django 6.0.9, MySQL InnoDB, Bootstrap 5, Chart.js, ReportLab |
| **Mô hình kiến trúc** | Modular Monolith (Service–Selector Pattern), `transaction.atomic()` & khóa `select_for_update()` |
| **Quy mô nghiệp vụ** | **25/25 User Stories (97/97 Story Points)** + **UC-26 Tính tổng báo giá tại máy chủ** |
| **Phạm vi hoàn thiện** | 23 Stories cốt lõi + **US-24** (Nhắc lịch bảo dưỡng) + **US-25** (Quản lý kho phụ tùng) |
| **Tính năng nâng cao** | Tự động đề xuất dịch vụ/phụ tùng (AI Gemini + Rule-Based), Duyệt báo giá chọn lọc, Đặt cọc 30% VietQR, Hoàn thành hàng loạt công việc KTV, Tự động gửi Hóa đơn PDF tiếng Việt qua Gmail, Tự động mở khung giờ hẹn 7 ngày tới |
| **Giao diện & UX** | Chủ đạo Xanh dương (`#0099CC`) & Trắng, Trang chủ 3 banner tự chuyển sau 1.5s, Modal xác nhận 2 bước |

---

## 2. CÁC TÍNH NĂNG NỔI BẬT

### Phân quyền 3 Vai trò (RBAC chặt chẽ tại máy chủ)
- **Khách hàng (`customer`):** Đăng ký tài khoản, quản lý phương tiện (hiển thị tên xe trước biển số), đặt lịch hẹn chọn ngày & khung giờ còn trống, duyệt báo giá chọn lọc (Bắt buộc / Tự chọn), chuyển khoản đặt cọc 30% qua VietQR, theo dõi tiến độ sửa chữa, xem/in chứng từ và nhận Hóa đơn PDF qua email khi bàn giao xe.
- **Kỹ thuật viên (`technician`):** Đăng nhập (hỗ trợ bắt buộc đổi mật khẩu lần đầu), nhận việc kiểm tra & sửa chữa, ghi kết quả kiểm tra kèm **Đề xuất dịch vụ / phụ tùng tự động**, tích chọn nhiều công việc sửa chữa để **hoàn thành hàng loạt** và xem danh mục công việc đã thực hiện.
- **Quản lý gara (`manager`):** Quản lý tài khoản KTV, quản lý danh mục 50 dịch vụ/phụ tùng & tồn kho, duyệt lịch hẹn, tiếp nhận xe (theo lịch hoặc khách vãng lai), lập & gửi báo giá gốc / phát sinh, duyệt khoản cọc 30% (tự động trừ công nợ), phân công KTV, nghiệm thu KCS, thu tiền, bàn giao xe và theo dõi Báo cáo doanh thu.

### Điểm sáng kỹ thuật & nghiệp vụ
1. **Đề xuất dịch vụ & phụ tùng tự động khi kiểm tra (Hybrid AI Gemini + Rule-Based):**
   - Trong màn hình kiểm tra xe (`UC-11`), KTV nhập triệu chứng, phát hiện và đề xuất kỹ thuật rồi bấm **Đề xuất dịch vụ / phụ tùng**.
   - Hệ thống ưu tiên gọi **Google Gemini API** (nếu có `GEMINI_API_KEY`) và tự động chuyển về **bộ phân tích kỹ thuật tiếng Việt nội bộ** (12 nhóm lỗi ô tô cốt lõi) khi không có key/mất mạng — tự động tích chọn đúng dịch vụ, phụ tùng thay thế, số lượng và phân loại **Bắt buộc / Tự chọn**.
2. **Tự động mở khung giờ tiếp nhận 7 ngày tới (`ensure_upcoming_slots`):**
   - Hệ thống tự động khởi tạo các khung giờ hành chính (Sáng `08:00–12:00`, Chiều `13:00–17:00`, sức chứa 3 xe/khung) cho 7 ngày tới theo giờ Việt Nam (`Asia/Ho_Chi_Minh`), tránh tình trạng hết hạn khung giờ đặt lịch.
3. **Duyệt báo giá chọn lọc & Snapshot đơn giá bất biến:**
   - Khách hàng có thể tích giữ hoặc bỏ chọn các hạng mục tùy chọn; các hạng mục bắt buộc an toàn (`is_mandatory`) được khóa mặc định. Đơn giá được chụp snapshot theo từng phiên bản báo giá (`revision`) để không bị ảnh hưởng khi bảng giá danh mục thay đổi.
4. **Đặt cọc trước 30% minh bạch & Khấu trừ công nợ rõ ràng:**
   - Khách hàng đặt cọc chuyển khoản kèm mã VietQR; Quản lý thấy ngay cảnh báo & nút **Duyệt cọc** trong thẻ *Chi phí & Thanh toán* và màn hình *Thu tiền* để xác nhận trừ thẳng 30% vào số tiền còn lại. Khi hủy phiếu trước sửa chữa, hệ thống tự động chuyển cọc sang trạng thái **Đã hoàn cọc (`REFUNDED`)**.
5. **Hoàn thành hàng loạt công việc sửa chữa cho KTV:**
   - KTV có thể tích chọn nhiều mục công việc `REPAIR` trên Dashboard hoặc Danh sách công việc để hoàn thành cùng lúc trong một giao dịch nguyên tử; hệ thống tự động trừ tồn kho phụ tùng và chuyển phiếu sang `AWAITING_CHECK` khi tất cả hạng mục đã xong.
6. **Tự động xuất & gửi Hóa đơn PDF tiếng Việt qua Gmail khi bàn giao xe:**
   - Khi Quản lý hoàn tất `Bàn giao xe`, hệ thống dùng **ReportLab** (font Unicode tiếng Việt) sinh file `HoaDon_<MãPhiếu>_<BiểnSố>.pdf` chứa đầy đủ chi tiết dịch vụ/phụ tùng, lịch sử cọc/thanh toán, mốc bảo dưỡng định kỳ kế tiếp (`+5.000 km` / `+6 tháng`) và tự động đính kèm gửi tới email của khách hàng.
7. **Quản lý kho phụ tùng (US-25), In chứng từ A4 & An toàn giao dịch:**
   - Theo dõi tồn kho phụ tùng, cảnh báo tồn thấp, ghi nhật ký biến động kho (`StockMovement`); hỗ trợ in báo giá, hóa đơn, biên bản bàn giao khổ A4; chống thanh toán lặp bằng `request_key` (Idempotency) và `payload_fingerprint`.

---

## 3. CẤU TRÚC DỰ ÁN

```text
automotive-garage-management/
├── README.md
└── garage_management/                 # Mã nguồn ứng dụng Django
    ├── garage_management/             # Cấu hình settings.py, urls.py, api_utils.py
    ├── accounts/                      # Xác thực, User (3 vai trò), quản lý KTV, lệnh seed_demo
    ├── customers/                     # Hồ sơ khách hàng, phương tiện, nhắc lịch bảo dưỡng (US-24)
    ├── catalog/                       # Danh mục dịch vụ/phụ tùng, kho & lịch sử biến động (US-25)
    ├── appointments/                  # Đặt lịch hẹn, tự động sinh slot 7 ngày, duyệt/hủy lịch
    ├── workshop/                      # Tiếp nhận, kiểm tra, ai_recommender.py, phân công, KCS, hoàn thành hàng loạt
    ├── quotations/                    # Lập báo giá, duyệt chọn lọc, phiên bản, báo giá phát sinh
    ├── payments/                      # Đặt cọc 30%, thu tiền chống lặp, bàn giao & pdf_invoice.py
    ├── reports/                       # Báo cáo doanh thu, phiếu hoàn tất, thống kê dịch vụ
    ├── audit/                         # Nhật ký kiểm toán thay đổi trạng thái (AuditEvent)
    ├── core/                          # Trang chủ, Dashboard 3 vai trò, Notification & gửi Email
    ├── templates/                     # Giao diện Bootstrap 5 & biểu mẫu in A4
    ├── static/                        # CSS (main.css tông #0099CC & Trắng), JS (main.js)
    ├── media/                         # 3 ảnh banner trang chủ (banner1.jpg, banner2.jpg, banner3.jpg)
    ├── .env.example                   # Mẫu cấu hình biến môi trường (DB, Gemini AI, Gmail SMTP)
    ├── requirements.txt               # Thư viện Python (Django, mysqlclient, Pillow, reportlab...)
    └── manage.py
```

---

## 4. HƯỚNG DẪN CÀI ĐẶT & KHỞI CHẠY NHANH

### Bước 1: Yêu cầu môi trường
- **Python:** 3.13 hoặc 3.14 (64-bit)
- **Database:** MySQL Server 8.0 / 8.4 (InnoDB, charset `utf8mb4`, port `3306`)

### Bước 2: Tạo môi trường ảo & cài đặt thư viện
```powershell
cd e:\automotive-garage-management\garage_management
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### Bước 3: Cấu hình biến môi trường (`.env`)
Sao chép `.env.example` thành `.env` trong thư mục `garage_management/` và điền thông tin máy bạn:

```dotenv
DJANGO_SECRET_KEY=dev-local-secret-key-change-in-production-2026
DJANGO_DEBUG=True
DJANGO_ALLOWED_HOSTS=127.0.0.1,localhost

# MySQL Database
DB_NAME=garage_db
DB_USER=root
DB_PASSWORD=your_mysql_password
DB_HOST=127.0.0.1
DB_PORT=3306

# (Tùy chọn) AI Gemini gợi ý dịch vụ/phụ tùng – nếu để trống hệ thống tự dùng bộ phân tích nội bộ
GEMINI_API_KEY=
GEMINI_MODEL=gemini-2.5-flash

# (Tùy chọn) Gmail SMTP để gửi thật hóa đơn PDF về Gmail khách hàng
# Dùng App Password 16 ký tự từ Google Account -> Security -> App passwords
DJANGO_EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=your_garage_gmail@gmail.com
EMAIL_HOST_PASSWORD=xxxx_xxxx_xxxx_xxxx
DEFAULT_FROM_EMAIL=GaraManager <your_garage_gmail@gmail.com>
```

### Bước 4: Khởi tạo CSDL
Đảm bảo dịch vụ MySQL (`MYSQL80`) đang chạy và đã tạo database `garage_db`, sau đó chạy:

```powershell
python manage.py migrate
```

### Bước 5: Chạy bộ kiểm thử tự động
```powershell
python manage.py test accounts customers catalog appointments workshop quotations payments reports audit core --noinput
```

### Bước 6: Khởi chạy máy chủ phát triển
```powershell
python manage.py runserver
```
---

## 5. TÀI KHOẢN TRẢI NGHIỆM DEMO (`seed_demo`)

| Vai trò | Email đăng nhập | Mật khẩu mặc định | Chức năng chính |
|---|---|---|---|
| **Admin (Superuser)** | `admin@gara.local` | `Demo@2026` | Toàn quyền hệ thống & trang `/admin/` |
| **Quản lý gara (Manager)** | `m1@gara.local` | `Demo@2026` | Duyệt lịch, tiếp nhận, báo giá, duyệt cọc, KCS, thu tiền, bàn giao, kho & báo cáo |
| **Kỹ thuật viên (Technician)** | `t1@gara.local` / `t2@gara.local` | `Demo@2026` | Kiểm tra xe & đề xuất tự động, tích chọn hoàn thành hàng loạt công việc |
| **Khách hàng (Customer)** | `c1@khach.local` / `c2@khach.local` | `Demo@2026` | Quản lý xe, đặt lịch hẹn, duyệt báo giá chọn lọc, đặt cọc 30%, nhận hóa đơn PDF |

---

## 6. BẢN QUYỀN & MỤC ĐÍCH HỌC THUẬT
Đồ án được xây dựng phục vụ mục đích nghiên cứu, học tập và bảo vệ tốt nghiệp chuyên ngành Công nghệ Thông tin tại Trường Đại học Kiến trúc Đà Nẵng.
