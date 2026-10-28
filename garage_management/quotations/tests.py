"""
quotations/tests.py – Unit tests cho Báo giá (US-12, 13, 14, 16).
"""

from decimal import Decimal
from django.test import TestCase

from accounts.models import User
from catalog.models import CatalogItem
from customers.models import CustomerProfile, Vehicle
from garage_management.api_utils import BusinessError
from quotations.models import Quotation, QuotationLine
from quotations.services import (
    add_quotation_line,
    create_quotation,
    decide_quotation,
    remove_quotation_line,
    send_quotation,
)
from workshop.models import RepairOrder, WorkTask
from workshop.services import receive_vehicle


class QuotationTests(TestCase):
    def setUp(self):
        # Users
        self.manager = User.objects.create_user(
            email="quote_mgr@test.com",
            full_name="Quản lý Báo giá",
            phone="0902000001",
            password="Password123@",
            role=User.ROLE_MANAGER,
        )
        self.cust_user = User.objects.create_user(
            email="quote_cust@test.com",
            full_name="Nguyễn Văn Báo Giá",
            phone="0902000002",
            password="Password123@",
            role=User.ROLE_CUSTOMER,
        )
        self.customer = CustomerProfile.objects.create(
            user=self.cust_user,
            full_name="Nguyễn Văn Báo Giá",
            phone="0902000002",
        )
        self.vehicle = Vehicle.objects.create(
            customer=self.customer,
            plate_normalized="29A-11122",
            brand="Honda",
            model="CR-V",
            manufacture_year=2021,
        )
        # Catalog items
        self.labor_item = CatalogItem.objects.create(
            code="SRV-OIL",
            name="Công thay nhớt",
            kind=CatalogItem.KIND_SERVICE,
            unit="Lần",
            reference_price=Decimal("150000"),
            is_active=True,
        )
        self.part_item = CatalogItem.objects.create(
            code="PRT-OIL-CASTROL",
            name="Nhớt Castrol Magnatec 4L",
            kind=CatalogItem.KIND_PART,
            unit="Can",
            reference_price=Decimal("650000"),
            is_active=True,
        )

        # Order
        self.order = receive_vehicle(
            actor=self.manager,
            vehicle_id=self.vehicle.pk,
            received_odometer=20000,
            initial_condition="Tốt",
            request_text="Bảo dưỡng 20.000 km",
        )

    def test_create_quotation_and_snapshot_lines(self):
        """US-12: Tạo báo giá và snapshot bất biến từ catalog."""
        quote = create_quotation(actor=self.manager, order=self.order, kind=Quotation.KIND_BASE)
        self.assertEqual(quote.status, Quotation.STATUS_DRAFT)

        # Thêm dòng công
        line1 = add_quotation_line(
            actor=self.manager,
            quotation_id=quote.pk,
            catalog_item_id=self.labor_item.pk,
            quantity=1,
            unit_price=Decimal("150000"),
        )
        self.assertEqual(line1.code_snapshot, "SRV-OIL")
        self.assertEqual(line1.name_snapshot, "Công thay nhớt")
        self.assertEqual(line1.unit_price, Decimal("150000"))
        self.assertEqual(line1.line_total, Decimal("150000"))

        # Thêm dòng vật tư
        line2 = add_quotation_line(
            actor=self.manager,
            quotation_id=quote.pk,
            catalog_item_id=self.part_item.pk,
            quantity=2,
            unit_price=Decimal("600000"),
        )
        self.assertEqual(line2.line_total, Decimal("1200000"))
        self.assertEqual(quote.lines.count(), 2)

    def test_send_and_decide_quotation_creates_tasks(self):
        """US-13: Khách duyệt báo giá -> tự động tạo WorkTask REPAIR và order chuyển REPAIRING."""
        quote = create_quotation(actor=self.manager, order=self.order, kind=Quotation.KIND_BASE)
        add_quotation_line(
            actor=self.manager,
            quotation_id=quote.pk,
            catalog_item_id=self.labor_item.pk,
            quantity=1,
        )
        add_quotation_line(
            actor=self.manager,
            quotation_id=quote.pk,
            catalog_item_id=self.part_item.pk,
            quantity=1,
        )

        # Gửi báo giá
        send_quotation(actor=self.manager, quotation_id=quote.pk)
        quote.refresh_from_db()
        self.assertEqual(quote.status, Quotation.STATUS_PENDING)

        # Khách duyệt qua portal
        decide_quotation(
            actor=self.cust_user,
            quotation_id=quote.pk,
            decision="ACCEPTED",
            note="Đồng ý sửa chữa theo báo giá",
        )
        quote.refresh_from_db()
        self.order.refresh_from_db()

        self.assertEqual(quote.status, Quotation.STATUS_ACCEPTED)
        self.assertEqual(quote.decision_channel, "PORTAL")
        self.assertEqual(self.order.status, RepairOrder.STATUS_REPAIRING)

        # Kiểm tra tự động tạo 2 repair tasks
        repair_tasks = self.order.tasks.filter(kind=WorkTask.KIND_REPAIR)
        self.assertEqual(repair_tasks.count(), 2)

    def test_supplement_quotation_flow(self):
        """US-16: Báo giá bổ sung khi đang sửa chữa."""
        # Chuyển order sang REPAIRING
        self.order.status = RepairOrder.STATUS_REPAIRING
        self.order.save(update_fields=["status"])

        # Tạo báo giá phát sinh (SUPPLEMENT)
        supp_quote = create_quotation(actor=self.manager, order=self.order, kind=Quotation.KIND_SUPPLEMENT)
        self.assertEqual(supp_quote.kind, Quotation.KIND_SUPPLEMENT)

        add_quotation_line(
            actor=self.manager,
            quotation_id=supp_quote.pk,
            catalog_item_id=self.part_item.pk,
            quantity=1,
        )
        send_quotation(actor=self.manager, quotation_id=supp_quote.pk)

        # Quản lý xác nhận trực tiếp (DIRECT)
        decide_quotation(
            actor=self.manager,
            quotation_id=supp_quote.pk,
            decision="ACCEPTED",
            channel="DIRECT",
            confirmed_person="Khách gọi điện thoại xác nhận",
            note="Khách gọi điện thoại xác nhận đồng ý phát sinh",
        )
        supp_quote.refresh_from_db()
        self.assertEqual(supp_quote.status, Quotation.STATUS_ACCEPTED)
        self.assertEqual(supp_quote.decision_channel, "DIRECT")

        # Đã tạo thêm repair task
        self.assertTrue(self.order.tasks.filter(quote_line__quotation=supp_quote).exists())
