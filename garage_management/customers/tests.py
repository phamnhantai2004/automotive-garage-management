"""
customers/tests.py – Unit tests cho US-05: Quản lý thông tin xe.
"""

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from customers.models import CustomerProfile, Vehicle
from customers.services import (
    add_vehicle,
    deactivate_vehicle,
    update_customer_profile,
    update_vehicle,
)
from garage_management.api_utils import BusinessError


class VehicleServiceTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="cust_veh@test.com",
            full_name="Nguyễn Văn Xe",
            phone="0904000001",
            password="Password123@",
            role=User.ROLE_CUSTOMER,
        )
        self.profile = CustomerProfile.objects.create(
            user=self.user,
            full_name="Nguyễn Văn Xe",
            phone="0904000001",
        )

    def test_add_vehicle_normalizes_plate(self):
        veh = add_vehicle(
            actor=self.user,
            customer_profile=self.profile,
            plate_raw="30a - 123.45",
            brand="Toyota",
            model="Camry",
            manufacture_year=2022,
        )
        self.assertEqual(veh.plate_normalized, "30A12345")
        self.assertEqual(veh.customer, self.profile)

    def test_add_vehicle_duplicate_plate_rejected(self):
        add_vehicle(
            actor=self.user,
            customer_profile=self.profile,
            plate_raw="30A-12345",
            brand="Toyota",
            model="Camry",
            manufacture_year=2022,
        )
        with self.assertRaises(BusinessError) as cm:
            add_vehicle(
                actor=self.user,
                customer_profile=self.profile,
                plate_raw="30A 123.45",
                brand="Honda",
                model="Civic",
                manufacture_year=2023,
            )
        self.assertEqual(cm.exception.code, "PLATE_TAKEN")

    def test_update_and_deactivate_vehicle(self):
        veh = add_vehicle(
            actor=self.user,
            customer_profile=self.profile,
            plate_raw="29B-99999",
            brand="Kia",
            model="Morning",
            manufacture_year=2020,
        )
        updated = update_vehicle(
            actor=self.user,
            vehicle_id=veh.pk,
            brand="Kia",
            model="Morning Si",
            manufacture_year=2021,
        )
        self.assertEqual(updated.model, "Morning Si")
        self.assertEqual(updated.manufacture_year, 2021)

        deactivated = deactivate_vehicle(actor=self.user, vehicle_id=veh.pk)
        self.assertFalse(deactivated.is_active)


class CustomerManagementPermissionTests(TestCase):
    def setUp(self):
        self.admin_user = User.objects.create_superuser(
            email="admin_test@gara.local",
            full_name="Admin Hệ Thống",
            phone="0901000000",
            password="Password123@",
        )
        self.manager_user = User.objects.create_user(
            email="manager_test@gara.local",
            full_name="Quản Lý Gara",
            phone="0901000001",
            password="Password123@",
            role=User.ROLE_MANAGER,
            is_staff=True,
        )
        self.customer_user = User.objects.create_user(
            email="cust_test@khach.local",
            full_name="Khách Hàng A",
            phone="0904000099",
            password="Password123@",
            role=User.ROLE_CUSTOMER,
        )
        self.customer_profile = CustomerProfile.objects.create(
            user=self.customer_user,
            full_name="Khách Hàng A",
            phone="0904000099",
            address="123 Đường ABC, Đà Nẵng",
        )

    def test_manager_and_admin_can_view_customer_list_and_detail(self):
        # Manager xem được danh sách và chi tiết khách hàng
        self.client.force_login(self.manager_user)
        resp_list = self.client.get(reverse("customers:customer_list"))
        self.assertEqual(resp_list.status_code, 200)
        self.assertContains(resp_list, "Khách Hàng A")

        resp_detail = self.client.get(
            reverse("customers:customer_detail", args=[self.customer_profile.pk])
        )
        self.assertEqual(resp_detail.status_code, 200)
        self.assertContains(resp_detail, "123 Đường ABC, Đà Nẵng")

        # Admin xem được danh sách và chi tiết khách hàng
        self.client.force_login(self.admin_user)
        resp_admin_list = self.client.get(reverse("customers:customer_list"))
        self.assertEqual(resp_admin_list.status_code, 200)
        resp_admin_detail = self.client.get(
            reverse("customers:customer_detail", args=[self.customer_profile.pk])
        )
        self.assertEqual(resp_admin_detail.status_code, 200)

    def test_manager_cannot_edit_customer_info(self):
        # Service layer chặn Manager thay đổi thông tin khách hàng
        with self.assertRaises(BusinessError) as cm:
            update_customer_profile(
                actor=self.manager_user,
                customer_id=self.customer_profile.pk,
                full_name="Tên Bị Đổi",
                phone="0909999999",
                address="Địa chỉ mới",
            )
        self.assertEqual(cm.exception.code, "FORBIDDEN")

        # View layer chặn Manager truy cập form sửa / POST sửa
        self.client.force_login(self.manager_user)
        resp = self.client.post(
            reverse("customers:customer_update", args=[self.customer_profile.pk]),
            {
                "full_name": "Tên Bị Đổi",
                "phone": "0909999999",
                "address": "Địa chỉ mới",
                "is_active": True,
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.customer_profile.refresh_from_db()
        self.assertEqual(self.customer_profile.full_name, "Khách Hàng A")

    def test_only_admin_can_edit_customer_info(self):
        # Admin cập nhật thành công và đồng bộ sang User
        self.client.force_login(self.admin_user)
        resp = self.client.post(
            reverse("customers:customer_update", args=[self.customer_profile.pk]),
            {
                "full_name": "Khách Hàng A (Đã Cập Nhật)",
                "phone": "0908888888",
                "address": "456 Nguyễn Văn Linh, Đà Nẵng",
                "is_active": True,
            },
        )
        self.assertRedirects(
            resp,
            reverse("customers:customer_detail", args=[self.customer_profile.pk]),
        )
        self.customer_profile.refresh_from_db()
        self.customer_user.refresh_from_db()
        self.assertEqual(self.customer_profile.full_name, "Khách Hàng A (Đã Cập Nhật)")
        self.assertEqual(self.customer_profile.phone, "0908888888")
        self.assertEqual(self.customer_profile.address, "456 Nguyễn Văn Linh, Đà Nẵng")
        self.assertEqual(self.customer_user.full_name, "Khách Hàng A (Đã Cập Nhật)")
        self.assertEqual(self.customer_user.phone, "0908888888")
