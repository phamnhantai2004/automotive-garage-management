"""
accounts/tests.py – Test User model, services và permissions.
"""

from django.test import TestCase
from django.core.exceptions import ValidationError

from .models import User
from .services import register_customer, create_technician, change_password


class UserManagerTest(TestCase):
    def test_create_user_normalizes_email(self):
        u = User.objects.create_user(
            email="Test@Example.COM", password="Pass123!", full_name="A", phone="0901234567"
        )
        self.assertEqual(u.email, "test@example.com")

    def test_create_user_hashed_password(self):
        u = User.objects.create_user(
            email="b@b.com", password="Pass123!", full_name="B", phone="0901234568"
        )
        self.assertTrue(u.check_password("Pass123!"))
        self.assertNotEqual(u.password, "Pass123!")

    def test_duplicate_email_raises(self):
        User.objects.create_user(email="dup@x.com", password="P@ss123", full_name="X", phone="0901111111")
        with self.assertRaises(Exception):
            User.objects.create_user(email="DUP@x.com", password="P@ss123", full_name="Y", phone="0902222222")

    def test_create_superuser_role_manager(self):
        su = User.objects.create_superuser(
            email="su@x.com", password="Pass!123", full_name="SU", phone="0900000001"
        )
        self.assertEqual(su.role, "manager")
        self.assertTrue(su.is_superuser)

    def test_role_choices(self):
        u = User(email="r@r.com", full_name="R", phone="0900000002", role="customer")
        u.set_password("P@ss123!")
        u.full_clean()  # Should not raise
        self.assertEqual(u.role, "customer")

    def test_invalid_role_raises(self):
        u = User(email="bad@r.com", full_name="Bad", phone="0900000003", role="admin")
        u.set_password("P@ss123!")
        with self.assertRaises(ValidationError):
            u.full_clean()

    def test_is_customer_property(self):
        u = User(role="customer")
        self.assertTrue(u.is_customer)
        self.assertFalse(u.is_technician)
        self.assertFalse(u.is_manager)

    def test_db_vendor_is_mysql(self):
        from django.db import connection
        self.assertEqual(connection.vendor, "mysql")


class RegisterCustomerServiceTest(TestCase):
    def test_register_creates_user_and_profile(self):
        from customers.models import CustomerProfile
        u = register_customer(
            full_name="Nguyễn A", phone="0911111111",
            email="a@a.com", password="StrongPass1!"
        )
        self.assertEqual(u.role, "customer")
        self.assertTrue(CustomerProfile.objects.filter(user=u).exists())

    def test_register_duplicate_email_raises(self):
        from garage_management.api_utils import BusinessError
        register_customer(full_name="A", phone="0911111112", email="dup@a.com", password="Pass123!")
        with self.assertRaises(BusinessError):
            register_customer(full_name="B", phone="0922222222", email="dup@a.com", password="Pass123!")

    def test_register_does_not_accept_manager_role(self):
        """register_customer luôn gán role=customer, không lấy từ client."""
        u = register_customer(full_name="C", phone="0933333333", email="c@a.com", password="Pass123!")
        self.assertEqual(u.role, "customer")


class TechnicianServiceTest(TestCase):
    def setUp(self):
        self.manager = User.objects.create_user(
            email="mgr@x.com", password="Pass123!", full_name="MGR", phone="0901010101", role="manager"
        )
        self.customer = User.objects.create_user(
            email="cust@x.com", password="Pass123!", full_name="CUST", phone="0902020202", role="customer"
        )

    def test_create_technician_sets_must_change_password(self):
        tech = create_technician(
            actor=self.manager, full_name="Tech", phone="0903030303",
            email="tech@x.com", initial_password="TechPass1!"
        )
        self.assertTrue(tech.must_change_password)
        self.assertEqual(tech.role, "technician")

    def test_non_manager_cannot_create_technician(self):
        from garage_management.api_utils import BusinessError
        with self.assertRaises(BusinessError):
            create_technician(
                actor=self.customer, full_name="T", phone="0904040404",
                email="t2@x.com", initial_password="Pass123!"
            )


class ChangePasswordServiceTest(TestCase):
    def test_change_password_clears_flag(self):
        u = User.objects.create_user(
            email="pw@x.com", password="Old123!", full_name="PW", phone="0906060606",
            must_change_password=True
        )
        change_password(user=u, current_password="Old123!", new_password="New123!")
        u.refresh_from_db()
        self.assertFalse(u.must_change_password)
        self.assertTrue(u.check_password("New123!"))

    def test_wrong_current_password_raises(self):
        from garage_management.api_utils import BusinessError
        u = User.objects.create_user(
            email="pw2@x.com", password="Correct1!", full_name="PW2", phone="0907070707"
        )
        with self.assertRaises(BusinessError):
            change_password(user=u, current_password="Wrong!", new_password="New123!")
