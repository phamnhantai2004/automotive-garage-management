"""
seed_demo: Tạo dữ liệu demo, chạy lặp không nhân bản.
python manage.py seed_demo
"""

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from catalog.models import CatalogItem
from customers.models import CustomerProfile, Vehicle
from appointments.models import AppointmentSlot


class Command(BaseCommand):
    help = "Tạo dữ liệu demo (M1, T1, T2, C1, C2, xe, danh mục, slot). Chạy lại không nhân bản."

    def handle(self, *args, **options):
        with transaction.atomic():
            self._create_users()
            self._create_customers_and_vehicles()
            self._create_catalog()
            self._create_slots()
        self.stdout.write(self.style.SUCCESS("✓ Seed demo hoàn tất."))

    def _create_users(self):
        # Admin (Superuser)
        admin_user, created = User.objects.get_or_create(
            email="admin@gara.local",
            defaults={
                "full_name": "Quản Trị Hệ Thống",
                "phone": "0901000000",
                "role": "manager",
                "is_staff": True,
                "is_superuser": True,
            },
        )
        if created:
            admin_user.set_password("Demo@2026")
            admin_user.save()
            self.stdout.write(f"  Tạo Admin: {admin_user.email}")
        else:
            self.stdout.write(f"  Đã có Admin: {admin_user.email}")

        # Manager M1
        m1, created = User.objects.get_or_create(
            email="m1@gara.local",
            defaults={
                "full_name": "Nguyễn Văn Quản Lý",
                "phone": "0901000001",
                "role": "manager",
                "is_staff": True,
            },
        )
        if created:
            m1.set_password("Demo@2026")
            m1.save()
            self.stdout.write(f"  Tạo M1: {m1.email}")
        else:
            self.stdout.write(f"  Đã có M1: {m1.email}")

        # Technician T1
        t1, created = User.objects.get_or_create(
            email="t1@gara.local",
            defaults={
                "full_name": "Trần Văn Kỹ Thuật",
                "phone": "0901000002",
                "role": "technician",
                "must_change_password": True,
            },
        )
        if created:
            t1.set_password("Demo@2026")
            t1.save()
            self.stdout.write(f"  Tạo T1: {t1.email}")

        # Technician T2
        t2, created = User.objects.get_or_create(
            email="t2@gara.local",
            defaults={
                "full_name": "Lê Văn Kỹ Thuật",
                "phone": "0901000003",
                "role": "technician",
                "must_change_password": True,
            },
        )
        if created:
            t2.set_password("Demo@2026")
            t2.save()
            self.stdout.write(f"  Tạo T2: {t2.email}")

        # Customer C1
        c1, created = User.objects.get_or_create(
            email="c1@khach.local",
            defaults={
                "full_name": "Phạm Văn Khách Một",
                "phone": "0911000001",
                "role": "customer",
            },
        )
        if created:
            c1.set_password("Demo@2026")
            c1.save()
            self.stdout.write(f"  Tạo C1: {c1.email}")

        # Customer C2
        c2, created = User.objects.get_or_create(
            email="c2@khach.local",
            defaults={
                "full_name": "Hoàng Thị Khách Hai",
                "phone": "0911000002",
                "role": "customer",
            },
        )
        if created:
            c2.set_password("Demo@2026")
            c2.save()
            self.stdout.write(f"  Tạo C2: {c2.email}")

    def _create_customers_and_vehicles(self):
        # C1 profile + vehicles
        c1_user = User.objects.get(email="c1@khach.local")
        c1_profile, _ = CustomerProfile.objects.get_or_create(
            user=c1_user,
            defaults={
                "full_name": c1_user.full_name,
                "phone": c1_user.phone,
                "address": "123 Nguyễn Huệ, Q1, TP.HCM",
            },
        )
        Vehicle.objects.get_or_create(
            plate_normalized="51A12345",
            defaults={
                "customer": c1_profile,
                "brand": "Toyota",
                "model": "Camry",
                "manufacture_year": 2022,
            },
        )
        Vehicle.objects.get_or_create(
            plate_normalized="51A67890",
            defaults={
                "customer": c1_profile,
                "brand": "Honda",
                "model": "Civic",
                "manufacture_year": 2023,
            },
        )

        # C2 profile + vehicle
        c2_user = User.objects.get(email="c2@khach.local")
        c2_profile, _ = CustomerProfile.objects.get_or_create(
            user=c2_user,
            defaults={
                "full_name": c2_user.full_name,
                "phone": c2_user.phone,
                "address": "456 Lê Lợi, Q3, TP.HCM",
            },
        )
        Vehicle.objects.get_or_create(
            plate_normalized="43A11111",
            defaults={
                "customer": c2_profile,
                "brand": "Mazda",
                "model": "CX-5",
                "manufacture_year": 2024,
            },
        )

        # Walk-in customer (no user account)
        walk_in, _ = CustomerProfile.objects.get_or_create(
            phone="0999888777",
            user=None,
            defaults={
                "full_name": "Khách vãng lai Demo",
                "address": "",
            },
        )

        self.stdout.write("  Khách hàng và xe đã sẵn sàng.")

    def _create_catalog(self):
        # Ngừng sử dụng các mã demo cũ bị trùng lặp ngữ nghĩa (giữ lại bản ghi cho lịch sử báo giá)
        legacy_codes = ["SVC-001", "SVC-002", "SVC-003", "PART-001", "PART-002", "PART-003"]
        CatalogItem.objects.filter(code__in=legacy_codes).update(is_active=False)

        # Danh mục chuẩn hóa: (code, kind, name, unit, reference_price, low_stock_threshold, is_mandatory)
        items = [
            # --- 1. DỊCH VỤ BẮT BUỘC PHẢI LÀM (14 mục: is_mandatory=True) ---
            ("SVC-DIAG", "SERVICE", "Chẩn đoán lỗi ECU & hệ thống điện", "Lần", 250000, 0, True),
            ("SVC-OIL", "SERVICE", "Thay nhớt động cơ & lọc nhớt", "Lần", 150000, 0, True),
            ("SVC-MAINT-5K", "SERVICE", "Bảo dưỡng định kỳ cấp nhỏ (5.000 – 10.000 km)", "Gói", 300000, 0, True),
            ("SVC-MAINT-20K", "SERVICE", "Bảo dưỡng định kỳ cấp trung (20.000 – 30.000 km)", "Gói", 600000, 0, True),
            ("SVC-MAINT-40K", "SERVICE", "Bảo dưỡng định kỳ cấp lớn (40.000 – 80.000 km)", "Gói", 1200000, 0, True),
            ("SVC-BRAKE", "SERVICE", "Bảo dưỡng & vệ sinh phanh 4 bánh", "Gói", 350000, 0, True),
            ("SVC-BRAKE-LATHE", "SERVICE", "Láng đĩa phanh công nghệ cao (2 đĩa)", "Cặp", 400000, 0, True),
            ("SVC-COOLANT", "SERVICE", "Súc rửa & thay nước làm mát", "Lần", 200000, 0, True),
            ("SVC-SPARK", "SERVICE", "Công thay bugi đánh lửa", "Lần", 100000, 0, True),
            ("SVC-BELT", "SERVICE", "Công thay dây curoa tổng & bi tăng/tỳ", "Lần", 250000, 0, True),
            ("SVC-SUSP", "SERVICE", "Công thay giảm xóc trước / sau", "Cặp", 350000, 0, True),
            ("SVC-ROTIN", "SERVICE", "Công thay rô-tuyn lái / cân bằng / càng A", "Bên", 250000, 0, True),
            ("SVC-ALT-STARTER", "SERVICE", "Bảo dưỡng máy phát điện / củ đề khởi động", "Lần", 400000, 0, True),
            ("SVC-ATF", "SERVICE", "Thay dầu hộp số tự động tuần hoàn", "Lần", 500000, 0, True),

            # --- 2. DỊCH VỤ TÙY CHỌN / KHUYẾN NGHỊ (8 mục: is_mandatory=False) ---
            ("SVC-WASH", "SERVICE", "Rửa xe bọt tuyết & dọn nội thất", "Lần", 120000, 0, False),
            ("SVC-ENG-WASH", "SERVICE", "Vệ sinh & dưỡng khoang động cơ chuyên sâu", "Gói", 450000, 0, False),
            ("SVC-AC", "SERVICE", "Vệ sinh & nạp ga điều hòa máy lạnh", "Gói", 450000, 0, False),
            ("SVC-AC-DEEP", "SERVICE", "Nội soi vệ sinh dàn lạnh điều hòa & khử mùi Ozone", "Gói", 650000, 0, False),
            ("SVC-INJECTOR", "SERVICE", "Vệ sinh kim phun & buồng đốt", "Gói", 400000, 0, False),
            ("SVC-THROTTLE", "SERVICE", "Vệ sinh cổ ga & van không tải", "Lần", 200000, 0, False),
            ("SVC-ALIGN", "SERVICE", "Cân chỉnh góc đặt bánh xe & độ chụm", "Lần", 300000, 0, False),
            ("SVC-TIRE-BAL", "SERVICE", "Đảo lốp & cân bằng động 4 bánh", "Gói", 200000, 0, False),

            # --- 3. PHỤ TÙNG BẮT BUỘC KHI SỬA CHỮA / THAY THẾ (22 mục: is_mandatory=True) ---
            ("PRT-OIL-CASTROL", "PART", "Nhớt Castrol Magnatec 5W-30 (Can 4L)", "Can", 680000, 10, True),
            ("PRT-OIL-TOTAL", "PART", "Nhớt Total Quartz 9000 (Can 4L)", "Can", 850000, 10, True),
            ("PRT-ATF-WS", "PART", "Dầu hộp số tự động ATF WS (Can 4L)", "Can", 950000, 5, True),
            ("PRT-FILTER-OIL", "PART", "Lọc dầu nhớt động cơ chính hãng", "Cái", 120000, 15, True),
            ("PRT-FILTER-FUEL", "PART", "Lọc nhiên liệu (Lọc xăng) trong thùng", "Cái", 480000, 5, True),
            ("PRT-BRAKE-FLUID", "PART", "Dầu phanh DOT 4 (Chai 1L)", "Chai", 190000, 10, True),
            ("PRT-PAD-FRONT", "PART", "Bộ má phanh trước Ceramic", "Bộ", 750000, 5, True),
            ("PRT-PAD-REAR", "PART", "Bộ má phanh sau Ceramic", "Bộ", 650000, 5, True),
            ("PRT-DISC-FRONT", "PART", "Đĩa phanh trước thông gió", "Cái", 950000, 4, True),
            ("PRT-COOLANT", "PART", "Nước làm mát động cơ (Can 4L)", "Can", 280000, 8, True),
            ("PRT-THERMOSTAT", "PART", "Van hằng nhiệt động cơ", "Cái", 350000, 3, True),
            ("PRT-WATER-PUMP", "PART", "Bơm nước làm mát động cơ", "Cái", 1150000, 2, True),
            ("PRT-BELT", "PART", "Dây curoa tổng động cơ", "Sợi", 380000, 5, True),
            ("PRT-TENSIONER", "PART", "Cụm bi tăng dây curoa tổng", "Cụm", 780000, 3, True),
            ("PRT-BATTERY-GS", "PART", "Bình ắc quy GS 12V-60Ah", "Bình", 1450000, 3, True),
            ("PRT-SPARK-IRIDIUM", "PART", "Bugi Iridium cao cấp", "Cái", 180000, 12, True),
            ("PRT-COIL-IGN", "PART", "Bô-bin đánh lửa (Mobin sườn) Denso", "Cái", 850000, 4, True),
            ("PRT-FUSE-RELAY", "PART", "Rơ-le điện 12V-40A Bosch", "Cái", 90000, 10, True),
            ("PRT-SHOCK-FRONT", "PART", "Giảm xóc (Phuộc nhún) trước KYB", "Cái", 1350000, 4, True),
            ("PRT-SHOCK-REAR", "PART", "Giảm xóc (Phuộc nhún) sau KYB", "Cái", 1100000, 4, True),
            ("PRT-TIE-ROD", "PART", "Rô-tuyn lái ngoài / Rô-tuyn cân bằng", "Cái", 420000, 6, True),
            ("PRT-WHEEL-BEARING", "PART", "Bi moay-ơ (Bạc đạn bánh xe)", "Cái", 890000, 4, True),

            # --- 4. PHỤ TÙNG TÙY CHỌN / NÂNG CẤP (6 mục: is_mandatory=False) ---
            ("PRT-FILTER-AC", "PART", "Lọc gió điều hòa than hoạt tính", "Cái", 220000, 10, False),
            ("PRT-FILTER-AIR", "PART", "Lọc gió động cơ", "Cái", 180000, 10, False),
            ("PRT-WIPER", "PART", "Cần gạt mưa Silicone Bosch", "Cặp", 320000, 6, False),
            ("PRT-INJ-CLEANER", "PART", "Dung dịch súc rửa kim phun & buồng đốt 3M", "Chai", 220000, 10, False),
            ("PRT-GAS-R134A", "PART", "Ga lạnh điều hòa R134a chính hãng", "Kg", 350000, 10, False),
            ("PRT-BULB-LED", "PART", "Bóng đèn pha LED tăng sáng H4/H7/H11", "Cặp", 950000, 4, False),
        ]
        for code, kind, name, unit, price, threshold, is_mandatory in items:
            CatalogItem.objects.update_or_create(
                code=code,
                defaults={
                    "kind": kind,
                    "name": name,
                    "unit": unit,
                    "reference_price": price,
                    "low_stock_threshold": threshold,
                    "is_mandatory": is_mandatory,
                    "is_active": True,
                },
            )
        self.stdout.write(
            f"  Danh mục {len(items)} mục (22 SERVICE + 28 PART) đã được cập nhật và chuẩn hóa."
        )

    def _create_slots(self):
        from datetime import timedelta

        now = timezone.now()
        tomorrow = now.replace(hour=8, minute=0, second=0, microsecond=0) + timedelta(days=1)

        for i in range(5):
            start = tomorrow + timedelta(hours=i)
            end = start + timedelta(hours=1)
            AppointmentSlot.objects.get_or_create(
                start_at=start,
                defaults={
                    "end_at": end,
                    "capacity": 2,
                    "is_open": True,
                },
            )
        self.stdout.write("  5 khung tiếp nhận ngày mai đã sẵn sàng.")
