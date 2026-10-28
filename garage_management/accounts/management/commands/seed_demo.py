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
        items = [
            ("SVC-001", "SERVICE", "Thay nhớt động cơ", "lần", 200000),
            ("SVC-002", "SERVICE", "Cân chỉnh bánh xe", "lần", 150000),
            ("SVC-003", "SERVICE", "Vệ sinh kim phun", "lần", 350000),
            ("PART-001", "PART", "Lọc nhớt", "cái", 80000),
            ("PART-002", "PART", "Má phanh trước", "bộ", 450000),
            ("PART-003", "PART", "Bugi đánh lửa", "cái", 120000),
        ]
        for code, kind, name, unit, price in items:
            CatalogItem.objects.get_or_create(
                code=code,
                defaults={
                    "kind": kind,
                    "name": name,
                    "unit": unit,
                    "reference_price": price,
                },
            )
        self.stdout.write("  Danh mục 3 SERVICE + 3 PART đã sẵn sàng.")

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
