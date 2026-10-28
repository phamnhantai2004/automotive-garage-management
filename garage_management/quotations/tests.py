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
        self.technician = User.objects.create_user(
            email="quote_tech@test.com",
            full_name="Kỹ Thuật Viên Báo Giá",
            phone="0902000003",
            password="Password123@",
            role=User.ROLE_TECHNICIAN,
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

    def test_selective_quotation_approval_creates_only_accepted_tasks(self):
        """Khách hàng bỏ bớt 1 dịch vụ: chỉ tạo task cho mục được chọn, tổng tiền tính theo mục chọn."""
        quote = create_quotation(actor=self.manager, order=self.order, kind=Quotation.KIND_BASE)
        line1 = add_quotation_line(
            actor=self.manager,
            quotation_id=quote.pk,
            catalog_item_id=self.labor_item.pk,
            quantity=1,
            unit_price=Decimal("150000"),
        )
        line2 = add_quotation_line(
            actor=self.manager,
            quotation_id=quote.pk,
            catalog_item_id=self.part_item.pk,
            quantity=1,
            unit_price=Decimal("650000"),
        )
        send_quotation(actor=self.manager, quotation_id=quote.pk)

        # Khách chỉ duyệt line1 (công thay nhớt), bỏ qua line2 (nhớt)
        decide_quotation(
            actor=self.cust_user,
            quotation_id=quote.pk,
            decision="ACCEPTED",
            accepted_line_ids=[line1.pk],
            note="Khách đã tự mang nhớt, chỉ làm công",
        )
        quote.refresh_from_db()
        line1.refresh_from_db()
        line2.refresh_from_db()

        self.assertTrue(line1.is_accepted)
        self.assertFalse(line2.is_accepted)

        # Tổng tiền chỉ là 150.000, raw_total là 800.000
        self.assertEqual(quote.total, Decimal("150000"))
        self.assertEqual(quote.raw_total, Decimal("800000"))

        # Chỉ có 1 WorkTask được tạo (cho line1)
        repair_tasks = self.order.tasks.filter(kind=WorkTask.KIND_REPAIR)
        self.assertEqual(repair_tasks.count(), 1)
        self.assertEqual(repair_tasks.first().quote_line_id, line1.pk)

    def test_selective_quotation_approval_requires_at_least_one_item(self):
        """Khách bấm đồng ý nhưng bỏ chọn tất cả mục -> báo lỗi yêu cầu chọn ít nhất 1 mục."""
        quote = create_quotation(actor=self.manager, order=self.order, kind=Quotation.KIND_BASE)
        add_quotation_line(
            actor=self.manager,
            quotation_id=quote.pk,
            catalog_item_id=self.labor_item.pk,
            quantity=1,
        )
        send_quotation(actor=self.manager, quotation_id=quote.pk)

        with self.assertRaises(BusinessError) as ctx:
            decide_quotation(
                actor=self.cust_user,
                quotation_id=quote.pk,
                decision="ACCEPTED",
                accepted_line_ids=[],
            )
        self.assertEqual(ctx.exception.code, "NO_LINE_SELECTED")

    def test_technician_can_create_and_send_quotation(self):
        """Kỹ thuật viên có quyền lập báo giá, thêm dòng và gửi báo giá cho khách hàng."""
        quote = create_quotation(actor=self.technician, order=self.order, kind=Quotation.KIND_BASE)
        self.assertEqual(quote.created_by, self.technician)
        self.assertEqual(quote.status, Quotation.STATUS_DRAFT)

        line = add_quotation_line(
            actor=self.technician,
            quotation_id=quote.pk,
            catalog_item_id=self.labor_item.pk,
            quantity=1,
            unit_price=Decimal("150000"),
        )
        self.assertEqual(quote.lines.count(), 1)

        # Kỹ thuật viên gửi báo giá cho khách
        send_quotation(actor=self.technician, quotation_id=quote.pk)
        quote.refresh_from_db()
        self.assertEqual(quote.status, Quotation.STATUS_PENDING)
        self.assertIsNotNone(quote.sent_at)

