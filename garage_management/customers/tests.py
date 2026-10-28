"""
customers/tests.py – Unit tests cho US-05: Quản lý thông tin xe.
"""

from django.test import TestCase

from accounts.models import User
from customers.models import CustomerProfile, Vehicle
from customers.services import add_vehicle, deactivate_vehicle, update_vehicle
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
