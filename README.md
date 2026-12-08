# 🚗 HỆ THỐNG QUẢN LÝ DỊCH VỤ SỬA CHỮA & BẢO DƯỠNG Ô TÔ
## (Automotive Garage Management System)

[![Python](https://img.shields.io/badge/Python-3.13%20%7C%203.14-blue.svg)](https://www.python.org/)
[![Django](https://img.shields.io/badge/Django-6.0.9-green.svg)](https://www.djangoproject.com/)
[![MySQL](https://img.shields.io/badge/MySQL-8.4%20InnoDB-orange.svg)](https://www.mysql.com/)
[![Tests](https://img.shields.io/badge/Automated%20Tests-54%20PASS-brightgreen.svg)]()
[![Status](https://img.shields.io/badge/Status-Completed%20%26%20Verified-success.svg)]()

> Đồ án chuyên ngành Công nghệ Thông tin — Khoa CNTT, Trường Đại học Kiến trúc Đà Nẵng.  
> Ứng dụng web toàn diện số hóa toàn bộ quy trình dịch vụ cho một gara ô tô chuyên nghiệp: từ đặt lịch, tiếp nhận, chẩn đoán, báo giá chọn lọc, đặt cọc, sửa chữa, kiểm tra KCS, thanh toán, quản lý kho phụ tùng đến bàn giao xe và tự động nhắc lịch bảo dưỡng định kỳ.

---

## 📌 1. TỔNG QUAN DỰ ÁN

| Thông tin | Chi tiết |
|---|---|
| **Tên đề tài** | Xây dựng hệ thống quản lý dịch vụ sửa chữa và bảo dưỡng ô tô |
| **Công nghệ nền tảng** | Python 3.13+/3.14, Django 6.0.9, MySQL 8.4 Server, Bootstrap 5, Chart.js |
| **Mô hình kiến trúc** | Modular Monolith theo Service-Selector Pattern; Transaction Atomic & Lock (`select_for_update`) |
| **Quy mô tính năng** | **25/25 User Stories hoàn thành 100% (97/97 Story Points)** |
| **Phạm vi hoàn thiện** | 23 Stories cốt lõi + US-24 (Nhắc bảo dưỡng) + US-25 (Quản lý kho phụ tùng) |
| **Tính năng nâng cao** | Duyệt báo giá chọn lọc, Đặt cọc 30%, In ấn hóa đơn A4, Thông báo nội bộ |
| **Độ tin cậy kiểm thử** | **54/54 automated test cases đạt 100% PASS trên MySQL** |

---

## 🌟 2. CÁC TÍNH NĂNG NỔI BẬT

### 👤 Phân quyền & Quản trị tài khoản (3 Vai trò)
- **Khách hàng (Customer):** Đăng ký tài khoản, đăng nhập, quản lý thông tin xe, đặt lịch hẹn trực tuyến, duyệt báo giá chọn lọc, chuyển khoản đặt cọc 30%, theo dõi tiến độ sửa chữa xe thời gian thực, xem và in phiếu thanh toán, nhận thông báo nhắc bảo dưỡng.
- **Kỹ thuật viên (Technician):** Đăng nhập với mật khẩu khởi tạo (bắt buộc đổi mật khẩu lần đầu), xem danh sách xe và công việc được phân công, ghi nhận kết quả chẩn đoán kỹ thuật, gửi trực tiếp bản nháp báo giá, cập nhật tiến độ thi công.
- **Quản lý gara (Manager):** Quản lý nhân sự kỹ thuật, cấu hình danh mục dịch vụ/phụ tùng, quản lý tồn kho và biến động kho, xác nhận lịch hẹn, lập phiếu tiếp nhận xe, phân công thợ, phát hành báo giá và báo giá phát sinh, kiểm tra chất lượng xuất xưởng (KCS), ghi nhận thanh toán và phê duyệt cọc 30%, bàn giao xe, xem báo cáo doanh thu và dịch vụ.

### ⚙️ Điểm sáng kỹ thuật & Nghiệp vụ chuyên sâu
1. **Duyệt báo giá chọn lọc (Selective Quotation Approval):** Khách hàng có thể tick chọn duyệt từng hạng mục sửa chữa không bắt buộc; các hạng mục bắt buộc an toàn kỹ thuật (`is_mandatory`) được khóa chọn mặc định; bảo toàn snapshot đơn giá bất biến theo phiên bản (`Quotation Revision`).
2. **Quy trình đặt cọc 30% minh bạch:** Đối với đơn sửa chữa giá trị cao, hệ thống sinh khoản cọc 30% kèm thông tin tài khoản ngân hàng; Quản lý có màn hình phê duyệt hoặc từ chối cọc chuyển khoản; tự động khấu trừ công nợ.
3. **Quản lý kho phụ tùng đơn giản (US-25):** Theo dõi số lượng tồn kho thực tế, ngưỡng cảnh báo tồn thấp, tự động xuất kho phụ tùng khi hoàn tất sửa chữa, ghi nhận lịch sử biến động kho (`StockMovement`).
4. **Tự động nhắc lịch bảo dưỡng xe (US-24):** Tự động tính toán mốc km (+5.000 km) và mốc ngày (+6 tháng) kế tiếp khi bàn giao xe; hiển thị cảnh báo trực quan trên Dashboard và chi tiết xe kèm nút bấm đặt lịch tức thời.
5. **Biểu mẫu in ấn chứng từ chuẩn khổ A4:** Thiết kế 3 trang in ấn chuyên nghiệp (In báo giá, Hóa đơn dịch vụ, Biên bản bàn giao xe) hỗ trợ in trực tiếp từ trình duyệt (`window.print()`).
6. **Hệ thống thông báo nội bộ (`Notification`):** Tự động phát sinh thông báo trong ứng dụng cho khách hàng, kỹ thuật viên và quản lý khi có biến cố nghiệp vụ kèm chuông thông báo trên thanh điều hướng.
7. **Bảo mật và an toàn dữ liệu:** Chống CSRF trên 100% POST request; chống SQL Injection với Django ORM Parameterized queries; bảo vệ phiên với `SESSION_COOKIE_HTTPONLY`; chống thanh toán trùng bằng **Idempotency-Key** và mã băm `payload_fingerprint`.

---

## 🏗️ 3. CẤU TRÚC DỰ ÁN

```
automotive-garage-management/
├── doc/                               # Toàn bộ tài liệu phân tích thiết kế chuẩn
│   ├── kehoach/                       # Kế hoạch chi tiết và tiến độ qua các tuần
│   │   ├── kehoachv1.md               # Kế hoạch khởi tạo ban đầu
│   │   └── Ke_hoach_code_chi_tiet_Gara_O_To_v2.md  # Kế hoạch code chi tiết v2.2
│   ├── t1/                            # Tuần 1: Yêu cầu & Kế hoạch
│   │   ├── BM01_User_Story_Gara_O_To.md            # 25 User Stories & AC
│   │   ├── BM02_Product_Backlog_Gara_O_To.md       # Product Backlog chi tiết
│   │   └── BM06_Project_Description_Gara_O_To.md   # Mô tả đề tài đồ án
│   ├── t2/                            # Tuần 2: Kiến trúc & Mô hình
│   │   ├── BM01_Use_Case_Specification_Gara_O_To.md # Đặc tả Use Case chi tiết
│   │   ├── BM02_Class_Specification_Gara_O_To.md    # Đặc tả Lớp & Dịch vụ
│   │   ├── BM03_ADR_Gara_O_To.md                    # 9 Quyết định kiến trúc ADR
│   │   ├── BM04_System_Architecture_Gara_O_To.md    # Tài liệu kiến trúc hệ thống
│   │   └── BM05_UML_Checklist_Gara_O_To.md          # Checklist kiểm tra UML
│   ├── t3/                            # Tuần 3: CSDL & Môi trường
│   │   ├── BM04_Database_Schema_Documentation_Gara_O_To.md # CSDL 18 bảng
│   │   ├── BM05_Environment_Setup_Guide_Gara_O_To.md       # Hướng dẫn môi trường
│   │   └── BM07_Definition_of_Done_Checklist_Gara_O_To.md  # Checklist DoD
│   ├── t4/                            # Tuần 4: Thiết kế API
│   │   └── BM01_Thiet_Ke_API_Gara_O_To.md           # Hợp đồng API chi tiết
│   ├── t5/                            # Tuần 5: Retrospective & Cải tiến
│   │   ├── BM02_Bao_Cao_Retrospective.docx/.md      # Báo cáo Sprint Retrospective
│   │   └── BM04_Theo_Doi_Cai_Tien.docx/.md          # Bảng theo dõi cải tiến
│   └── t6/                            # Tuần 6: Xác thực & Bảo mật
│       ├── BM01_Luong_Xac_Thuc.docx/.md             # Luồng xác thực & RBAC
│       ├── BM02_Checklist_Tich_Hop.docx/.md         # Danh sách kiểm tra tích hợp
│       └── BM04_Kiem_Tra_Bao_Mat.docx/.md           # Danh sách kiểm tra bảo mật
└── garage_management/                 # Mã nguồn ứng dụng Django
    ├── accounts/                      # Xác thực, User, phân quyền kỹ thuật viên
    ├── customers/                     # Quản lý khách hàng, phương tiện, nhắc bảo dưỡng
    ├── catalog/                       # Dịch vụ, phụ tùng, quản lý kho & biến động kho
    ├── appointments/                  # Đặt lịch hẹn, quản lý slot tiếp nhận
    ├── workshop/                      # Tiếp nhận xe, kiểm tra, phân công, KCS, bàn giao
    ├── quotations/                    # Báo giá, duyệt chọn lọc, phiên bản báo giá
    ├── payments/                      # Thanh toán, cọc 30%, chống lặp Idempotency
    ├── reports/                       # Báo cáo doanh thu & dịch vụ hoàn thành
    ├── audit/                         # Lưu vết nhật ký thay đổi trạng thái
    ├── core/                          # Thông báo nội bộ Notification, context processors
    ├── templates/                     # Hệ thống giao diện Bootstrap 5 & Mẫu in ấn
    ├── static/                        # CSS, JS, hình ảnh giao diện
    ├── manage.py
    └── requirements.txt
```

---

## 🚀 4. HƯỚNG DẪN KHỞI CHẠY NHANH (QUICK START)

### Bước 1: Chuẩn bị môi trường
- Python 3.13 hoặc 3.14 (64-bit)
- MySQL Server 8.4 (InnoDB, port 3306)

### Bước 2: Thiết lập môi trường ảo và cài đặt thư viện
```powershell
# Di chuyển vào thư mục dự án
cd e:\automotive-garage-management\garage_management

# Kích hoạt môi trường ảo (nếu dùng PowerShell)
.\.venv\Scripts\Activate.ps1

# Cài đặt các gói phụ thuộc
pip install -r requirements.txt
```

### Bước 3: Cấu hình biến môi trường
Tạo tệp `.env` trong thư mục `garage_management/` với nội dung:
```dotenv
SECRET_KEY=django-insecure-your-local-secret-key-change-it
DEBUG=True
DATABASE_URL=mysql://garage_dev:your_password@127.0.0.1:3306/garage_db
```

### Bước 4: Chạy Migration và Nạp dữ liệu mẫu Demo
```powershell
# Chạy migration tạo 18 bảng cơ sở dữ liệu
python manage.py migrate

# Nạp dữ liệu mẫu sạch cho kịch bản demo (Quản lý, Kỹ thuật viên, Khách hàng, Xe, Danh mục)
python manage.py seed_demo
```

### Bước 5: Chạy toàn bộ kiểm thử tự động (54 Tests)
```powershell
python manage.py test accounts customers catalog appointments workshop quotations payments reports audit core
```
*Kết quả:* `Ran 54 tests ... OK` (100% tests PASS).

### Bước 6: Khởi động máy chủ Web
```powershell
python manage.py runserver
```
Truy cập ứng dụng tại: **`http://127.0.0.1:8000/`**

---

## 👥 5. TÀI KHOẢN TRẢI NGHIỆM DEMO

Sau khi chạy lệnh `seed_demo`, hệ thống đã sẵn sàng với 3 tài khoản tương ứng 3 vai trò:

| Vai trò | Email đăng nhập | Mật khẩu mặc định | Giao diện điều hướng |
|---|---|---|---|
| **Quản lý gara (Manager)** | `manager@garage.local` | `admin123` | Dashboard Quản lý, Tiếp nhận, Báo giá, Thu tiền, Kho, Báo cáo |
| **Kỹ thuật viên (Technician)** | `tech1@garage.local` | `tech123` | Danh sách công việc, Ghi kết quả kiểm tra, Cập nhật tiến độ |
| **Khách hàng (Customer)** | `customer1@example.com` | `cust123` | Dashboard Khách hàng, Xe cá nhân, Đặt lịch hẹn, Duyệt báo giá |

---

## 📄 6. BẢN QUYỀN VÀ BẢO LƯU HỌC THUẬT
Đồ án được thực hiện phục vụ mục đích nghiên cứu, học tập và bảo vệ tốt nghiệp chuyên ngành Công nghệ Thông tin tại Trường Đại học Kiến trúc Đà Nẵng.
