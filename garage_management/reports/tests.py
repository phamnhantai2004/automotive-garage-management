"""
reports/tests.py – Unit tests cho Báo cáo hoạt động và doanh thu (US-22).
"""

from datetime import date, timedelta
from decimal import Decimal
import uuid

from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from catalog.models import CatalogItem
from customers.models import CustomerProfile, Vehicle
from payments.models import Payment
from quotations.models import Quotation, QuotationLine
from reports.forms import DateRangeForm
from reports.selectors import (
    get_completed_orders_summary,
    get_revenue_summary,
    get_service_usage_summary,
    parse_date_range_vn,
)
from workshop.models import Handover, RepairOrder


class ReportTests(TestCase):
    def setUp(self):
        # Users
        self.manager = User.objects.create_user(
            email="report_mgr@test.com",
            full_name="Quản lý Báo cáo",
            phone="0905000001",
            password="Password123@",
            role=User.ROLE_MANAGER,
        )
        self.technician = User.objects.create_user(
            email="report_tech@test.com",
            full_name="Kỹ thuật viên Báo cáo",
            phone="0905000002",
            password="Password123@",
            role=User.ROLE_TECHNICIAN,
        )
        self.cust_user = User.objects.create_user(
            email="report_cust@test.com",
            full_name="Khách hàng Báo cáo",
            phone="0905000003",
            password="Password123@",
            role=User.ROLE_CUSTOMER,
        )
        self.customer = CustomerProfile.objects.create(
            user=self.cust_user,
            full_name="Khách hàng Báo cáo",
            phone="0905000003",
        )
        self.vehicle = Vehicle.objects.create(
            customer=self.customer,
            plate_normalized="51A88888",
            brand="Toyota",
            model="Cross",
            manufacture_year=2022,
        )

        # Catalog items
        self.service_item = CatalogItem.objects.create(
            code="SRV-MAINT",
            name="Bảo dưỡng định kỳ",
            kind=CatalogItem.KIND_SERVICE,
            unit="Gói",
            reference_price=Decimal("300000"),
        )
        self.part_item = CatalogItem.objects.create(
            code="PRT-FILTER",
            name="Lọc dầu chính hãng",
            kind=CatalogItem.KIND_PART,
            unit="Cái",
            reference_price=Decimal("150000"),
        )

        # Orders & Payments setup
        self.order1 = RepairOrder.objects.create(
            vehicle=self.vehicle,
            customer=self.customer,
            code="RO-20261019-0001",
            received_odometer=10000,
            initial_condition="Tốt",
            request="Bảo dưỡng",
            status=RepairOrder.STATUS_DELIVERED,
        )
        self.quote1 = Quotation.objects.create(
            order=self.order1,
            kind=Quotation.KIND_BASE,
            status=Quotation.STATUS_ACCEPTED,
            created_by=self.manager,
        )
        # 1 service line (qty 2) & 1 part line (qty 1)
        self.qline_service = QuotationLine.objects.create(
            quotation=self.quote1,
            catalog_item=self.service_item,
            code_snapshot="SRV-MAINT",
            name_snapshot="Bảo dưỡng định kỳ",
            kind_snapshot="SERVICE",
            unit_snapshot="Gói",
            quantity=2,
            unit_price=Decimal("300000"),
        )
        self.qline_part = QuotationLine.objects.create(
            quotation=self.quote1,
            catalog_item=self.part_item,
            code_snapshot="PRT-FILTER",
            name_snapshot="Lọc dầu chính hãng",
            kind_snapshot="PART",
            unit_snapshot="Cái",
            quantity=1,
            unit_price=Decimal("150000"),
        )

        # Payments: 1 cash 400k, 1 transfer 350k
        self.pay1 = Payment.objects.create(
            order=self.order1,
            amount=Decimal("400000"),
            method=Payment.METHOD_CASH,
            request_key=uuid.uuid4().hex,
            payload_fingerprint="fp1",
            received_by=self.manager,
        )
        self.pay2 = Payment.objects.create(
            order=self.order1,
            amount=Decimal("350000"),
            method=Payment.METHOD_TRANSFER,
            request_key=uuid.uuid4().hex,
            payload_fingerprint="fp2",
            received_by=self.manager,
        )

        # Handover
        self.handover1 = Handover.objects.create(
            order=self.order1,
            delivered_by=self.manager,
            recipient_name="Khách hàng Báo cáo",
            notes="Đã giao đủ",
        )

    def test_date_range_form_validation(self):
        """Kiểm tra form lọc ngày: from_date <= to_date."""
        form_valid = DateRangeForm({"from_date": "2026-10-01", "to_date": "2026-10-19"})
        self.assertTrue(form_valid.is_valid())

        form_invalid = DateRangeForm({"from_date": "2026-10-20", "to_date": "2026-10-10"})
        self.assertFalse(form_invalid.is_valid())
        self.assertIn("Ngày bắt đầu không được lớn hơn ngày kết thúc.", form_invalid.non_field_errors())

    def test_revenue_summary(self):
        """US-22: Doanh thu tính đúng theo Payment thực thu trong kỳ."""
        today = timezone.now().date()
        start_dt, end_dt = parse_date_range_vn(today - timedelta(days=1), today + timedelta(days=1))

        rev = get_revenue_summary(start_dt, end_dt)
        # Tổng 400.000 + 350.000 = 750.000
        self.assertEqual(rev["total_revenue"], Decimal("750000"))
        self.assertEqual(rev["cash_revenue"], Decimal("400000"))
        self.assertEqual(rev["transfer_revenue"], Decimal("350000"))
        self.assertEqual(rev["payment_count"], 2)

    def test_completed_orders_and_service_usage(self):
        """US-22: Đếm Handover và SERVICE (PART không tính, quote cũ không tính)."""
        today = timezone.now().date()
        start_dt, end_dt = parse_date_range_vn(today - timedelta(days=1), today + timedelta(days=1))

        # Đếm Handover
        orders_data = get_completed_orders_summary(start_dt, end_dt)
        self.assertEqual(orders_data["count"], 1)

        # Đếm dịch vụ
        srv_data = get_service_usage_summary(start_dt, end_dt)
        # Chỉ có dòng SERVICE có quantity = 2, PART có quantity = 1 không được tính
        self.assertEqual(srv_data["total_count"], 2)
        self.assertEqual(len(srv_data["top_services"]), 1)
        self.assertEqual(srv_data["top_services"][0]["name_snapshot"], "Bảo dưỡng định kỳ")
        self.assertEqual(srv_data["top_services"][0]["total_qty"], 2)
        self.assertEqual(srv_data["top_services"][0]["total_amount"], Decimal("600000"))

    def test_empty_period_returns_zero(self):
        """Kỳ rỗng trả về 0, không gây lỗi NoneType hay crash."""
        past_date = date(2025, 1, 1)
        start_dt, end_dt = parse_date_range_vn(past_date, past_date + timedelta(days=1))

        rev = get_revenue_summary(start_dt, end_dt)
        self.assertEqual(rev["total_revenue"], Decimal("0"))
        self.assertEqual(rev["payment_count"], 0)

        orders_data = get_completed_orders_summary(start_dt, end_dt)
        self.assertEqual(orders_data["count"], 0)

        srv_data = get_service_usage_summary(start_dt, end_dt)
        self.assertEqual(srv_data["total_count"], 0)
        self.assertEqual(len(srv_data["top_services"]), 0)

    def test_report_views_permissions(self):
        """Chỉ Manager mới xem được báo cáo."""
        client = Client()

        # Customer bị chặn (redirect hoặc 403)
        client.force_login(self.cust_user)
        res_cust = client.get(reverse("reports:dashboard"))
        self.assertNotEqual(res_cust.status_code, 200)

        # Technician bị chặn
        client.force_login(self.technician)
        res_tech = client.get(reverse("reports:dashboard"))
        self.assertNotEqual(res_tech.status_code, 200)

        # Manager truy cập thành công
        client.force_login(self.manager)
        res_mgr = client.get(reverse("reports:dashboard"))
        self.assertEqual(res_mgr.status_code, 200)
        self.assertContains(res_mgr, "Báo cáo hoạt động & Doanh thu")
        self.assertContains(res_mgr, "750000")

        # Drill-down views
        res_pay = client.get(reverse("reports:payment_list"))
        self.assertEqual(res_pay.status_code, 200)

        res_orders = client.get(reverse("reports:completed_orders"))
        self.assertEqual(res_orders.status_code, 200)

        res_srv = client.get(reverse("reports:service_usage"))
        self.assertEqual(res_srv.status_code, 200)
