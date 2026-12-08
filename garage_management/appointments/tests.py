"""
appointments/tests.py – Unit tests cho US-07, US-08, US-09.
"""

from datetime import timedelta
from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from appointments.models import Appointment, AppointmentSlot
from appointments.services import book_appointment, confirm_appointment, cancel_appointment
from customers.models import CustomerProfile, Vehicle
from garage_management.api_utils import BusinessError


class AppointmentTests(TestCase):
    def setUp(self):
        # Tạo manager
        self.manager = User.objects.create_user(
            email="manager_appt@test.com",
            full_name="Quản lý Lịch",
            phone="0901000001",
            password="Password123@",
            role=User.ROLE_MANAGER,
        )
        # Tạo customer user và profile
        self.cust_user = User.objects.create_user(
            email="customer_appt@test.com",
            full_name="Nguyễn Văn A",
            phone="0901000002",
            password="Password123@",
            role=User.ROLE_CUSTOMER,
        )
        self.customer = CustomerProfile.objects.create(
            user=self.cust_user,
            full_name="Nguyễn Văn A",
            phone="0901000002",
        )
        # Tạo vehicle
        self.vehicle = Vehicle.objects.create(
            customer=self.customer,
            plate_normalized="51A-12345",
            brand="Toyota",
            model="Vios",
            manufacture_year=2021,
        )
        # Tạo slots
        now = timezone.now()
        self.future_slot = AppointmentSlot.objects.create(
            start_at=now + timedelta(days=1),
            end_at=now + timedelta(days=1, hours=2),
            capacity=1,
            is_open=True,
        )
        self.past_slot = AppointmentSlot.objects.create(
            start_at=now - timedelta(days=1),
            end_at=now - timedelta(days=1, hours=-2),
            capacity=2,
            is_open=True,
        )

    def test_book_appointment_success(self):
        appt = book_appointment(
            actor=self.cust_user,
            vehicle=self.vehicle,
            slot_id=self.future_slot.pk,
            need="Thay nhớt định kỳ",
        )
        self.assertEqual(appt.status, Appointment.STATUS_PENDING)
        self.assertEqual(appt.vehicle, self.vehicle)
        self.assertEqual(appt.slot, self.future_slot)

    def test_book_appointment_past_slot_rejected(self):
        with self.assertRaises(BusinessError) as cm:
            book_appointment(
                actor=self.cust_user,
                vehicle=self.vehicle,
                slot_id=self.past_slot.pk,
                need="Bảo dưỡng",
            )
        self.assertEqual(cm.exception.code, "SLOT_PAST")

    def test_book_appointment_duplicate_rejected(self):
        book_appointment(
            actor=self.cust_user,
            vehicle=self.vehicle,
            slot_id=self.future_slot.pk,
            need="Thay nhớt",
        )
        with self.assertRaises(BusinessError) as cm:
            book_appointment(
                actor=self.cust_user,
                vehicle=self.vehicle,
                slot_id=self.future_slot.pk,
                need="Thay nhớt tiếp",
            )
        self.assertEqual(cm.exception.code, "DUPLICATE_APPOINTMENT")

    def test_confirm_appointment_success(self):
        appt = book_appointment(
            actor=self.cust_user,
            vehicle=self.vehicle,
            slot_id=self.future_slot.pk,
            need="Thay nhớt",
        )
        confirmed_appt = confirm_appointment(actor=self.manager, appointment_id=appt.pk)
        self.assertEqual(confirmed_appt.status, Appointment.STATUS_CONFIRMED)

    def test_confirm_appointment_slot_full_rejected(self):
        # Slot capacity = 1
        appt1 = book_appointment(
            actor=self.cust_user,
            vehicle=self.vehicle,
            slot_id=self.future_slot.pk,
            need="Lần 1",
        )
        confirm_appointment(actor=self.manager, appointment_id=appt1.pk)

        # Tạo thêm vehicle 2 cho khách khác
        v2 = Vehicle.objects.create(
            customer=self.customer,
            plate_normalized="51B-99999",
            brand="Honda",
            model="City",
            manufacture_year=2022,
        )
        appt2 = book_appointment(
            actor=self.cust_user,
            vehicle=v2,
            slot_id=self.future_slot.pk,
            need="Lần 2",
        )
        with self.assertRaises(BusinessError) as cm:
            confirm_appointment(actor=self.manager, appointment_id=appt2.pk)
        self.assertEqual(cm.exception.code, "SLOT_FULL")

    def test_cancel_appointment_requires_reason(self):
        appt = book_appointment(
            actor=self.cust_user,
            vehicle=self.vehicle,
            slot_id=self.future_slot.pk,
            need="Thay nhớt",
        )
        with self.assertRaises(BusinessError) as cm:
            cancel_appointment(actor=self.cust_user, appointment_id=appt.pk, reason="   ")
        self.assertEqual(cm.exception.code, "REASON_REQUIRED")

        cancelled = cancel_appointment(actor=self.cust_user, appointment_id=appt.pk, reason="Bận việc đột xuất")
        self.assertEqual(cancelled.status, Appointment.STATUS_CANCELLED)

    def test_book_appointment_rejected_when_vehicle_in_workshop(self):
        from django.urls import reverse
        from workshop.models import RepairOrder

        order = RepairOrder.objects.create(
            code="RO-TEST-001",
            vehicle=self.vehicle,
            customer=self.customer,
            received_odometer=10000,
            initial_condition="Bình thường",
            request="Kiểm tra máy",
            status=RepairOrder.STATUS_REPAIRING,
        )
        self.assertTrue(self.vehicle.is_in_workshop)
        self.assertEqual(self.vehicle.active_repair_order, order)

        # Service chặn đặt lịch khi xe đang sửa ở gara
        with self.assertRaises(BusinessError) as cm:
            book_appointment(
                actor=self.cust_user,
                vehicle=self.vehicle,
                slot_id=self.future_slot.pk,
                need="Thay nhớt",
            )
        self.assertEqual(cm.exception.code, "VEHICLE_IN_WORKSHOP")

        # UI chọn xe hiển thị trạng thái "Đang sửa tại gara" và chặn truyền vehicle_id trực tiếp
        self.client.force_login(self.cust_user)
        resp_select = self.client.get(reverse("appointments:appointment_book"))
        self.assertEqual(resp_select.status_code, 200)
        self.assertContains(resp_select, "Đang sửa tại gara")

        resp_direct = self.client.get(
            f"{reverse('appointments:appointment_book')}?vehicle_id={self.vehicle.pk}"
        )
        self.assertRedirects(resp_direct, reverse("appointments:appointment_book"))

    def test_ensure_upcoming_slots_auto_generates_and_is_idempotent(self):
        from appointments.services import ensure_upcoming_slots

        AppointmentSlot.objects.all().delete()
        created_first = ensure_upcoming_slots(days=7, default_capacity=3)
        self.assertGreater(created_first, 0)
        total_after_first = AppointmentSlot.objects.filter(
            start_at__gt=timezone.now(), is_open=True
        ).count()
        self.assertEqual(total_after_first, created_first)

        # Gọi lần 2 không tạo trùng
        created_second = ensure_upcoming_slots(days=7, default_capacity=3)
        self.assertEqual(created_second, 0)
