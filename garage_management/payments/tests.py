"""
payments/tests.py – Unit tests cho Thanh toán và Bàn giao xe (US-19, US-20).
"""

from decimal import Decimal
import uuid
from django.test import TestCase

from accounts.models import User
from catalog.models import CatalogItem
from customers.models import CustomerProfile, Vehicle
from garage_management.api_utils import BusinessError
from core.models import Notification
from payments.models import Payment
from payments.services import (
    _calc_total_due,
    _calc_total_paid,
    calc_suggested_deposit,
    confirm_deposit,
    handover_vehicle,
    record_customer_deposit,
    record_payment,
)
from quotations.models import Quotation
from quotations.services import add_quotation_line, create_quotation, decide_quotation, send_quotation
from workshop.models import Handover, RepairOrder
from workshop.services import receive_vehicle


class PaymentTests(TestCase):
    def setUp(self):
        # Users
        self.manager = User.objects.create_user(
            email="pay_mgr@test.com",
            full_name="Quản lý Thu ngân",
            phone="0903000001",
            password="Password123@",
            role=User.ROLE_MANAGER,
        )
        self.cust_user = User.objects.create_user(
            email="pay_cust@test.com",
            full_name="Hoàng Thị Thanh Toán",
            phone="0903000002",
            password="Password123@",
            role=User.ROLE_CUSTOMER,
        )
        self.customer = CustomerProfile.objects.create(
            user=self.cust_user,
            full_name="Hoàng Thị Thanh Toán",
            phone="0903000002",
        )
        self.vehicle = Vehicle.objects.create(
            customer=self.customer,
            plate_normalized="30A-99988",
            brand="Kia",
            model="Seltos",
            manufacture_year=2022,
        )
        self.catalog_item = CatalogItem.objects.create(
            code="SRV-BRAKE",
            name="Bảo dưỡng phanh 4 bánh",
            kind=CatalogItem.KIND_SERVICE,
            unit="Gói",
            reference_price=Decimal("500000"),
            is_active=True,
        )

        # Order & Accepted Quotation
        self.order = receive_vehicle(
            actor=self.manager,
            vehicle_id=self.vehicle.pk,
            received_odometer=10000,
            initial_condition="Tốt",
            request_text="Bảo dưỡng phanh",
        )
        quote = create_quotation(actor=self.manager, order=self.order, kind=Quotation.KIND_BASE)
        add_quotation_line(
            actor=self.manager,
            quotation_id=quote.pk,
            catalog_item_id=self.catalog_item.pk,
            quantity=1,
            unit_price=Decimal("500000"),
        )
        send_quotation(actor=self.manager, quotation_id=quote.pk)
        decide_quotation(
            actor=self.manager,
            quotation_id=quote.pk,
            decision="ACCEPTED",
            channel="DIRECT",
            confirmed_person="Khách đồng ý",
        )

    def test_payment_not_allowed_before_ready(self):
        """US-19: Chỉ thu tiền khi order ở trạng thái READY."""
        # Order hiện đang REPAIRING sau khi duyệt báo giá
        with self.assertRaises(BusinessError) as cm:
            record_payment(
                actor=self.manager,
                order=self.order,
                amount=Decimal("500000"),
                method=Payment.METHOD_CASH,
                request_key=uuid.uuid4().hex,
            )
        self.assertEqual(cm.exception.code, "INVALID_STATUS")

    def test_payment_recording_and_idempotency(self):
        """US-19: Thu tiền thành công và kiểm tra idempotency."""
        self.order.status = RepairOrder.STATUS_READY
        self.order.save(update_fields=["status"])

        req_key = uuid.uuid4().hex
        p1 = record_payment(
            actor=self.manager,
            order=self.order,
            amount=Decimal("300000"),
            method=Payment.METHOD_CASH,
            request_key=req_key,
        )
        self.assertEqual(p1.amount, Decimal("300000"))
        self.assertEqual(_calc_total_paid(self.order), Decimal("300000"))

        # Gửi lại với cùng request_key (idempotency check)
        p1_retry = record_payment(
            actor=self.manager,
            order=self.order,
            amount=Decimal("300000"),
            method=Payment.METHOD_CASH,
            request_key=req_key,
        )
        self.assertEqual(p1_retry.pk, p1.pk)
        self.assertEqual(_calc_total_paid(self.order), Decimal("300000"))

        # Thu vượt quá số còn thiếu (500k - 300k = 200k còn thiếu, thu 300k -> lỗi)
        with self.assertRaises(BusinessError) as cm:
            record_payment(
                actor=self.manager,
                order=self.order,
                amount=Decimal("300000"),
                method=Payment.METHOD_TRANSFER,
                request_key=uuid.uuid4().hex,
            )
        self.assertEqual(cm.exception.code, "AMOUNT_EXCEEDS_REMAINING")

        # Thu nốt 200k còn thiếu
        p2 = record_payment(
            actor=self.manager,
            order=self.order,
            amount=Decimal("200000"),
            method=Payment.METHOD_TRANSFER,
            request_key=uuid.uuid4().hex,
        )
        self.assertEqual(_calc_total_paid(self.order), Decimal("500000"))

    def test_handover_requires_zero_balance_and_ready(self):
        """US-20: Bàn giao xe yêu cầu READY và đã thu đủ tiền."""
        self.order.status = RepairOrder.STATUS_READY
        self.order.save(update_fields=["status"])

        # Còn nợ 500k -> bàn giao lỗi
        with self.assertRaises(BusinessError) as cm:
            handover_vehicle(
                actor=self.manager,
                order=self.order,
                recipient_name="Hoàng Thị Thanh Toán",
            )
        self.assertEqual(cm.exception.code, "OUTSTANDING_BALANCE")

        # Thu tiền đủ 500k
        record_payment(
            actor=self.manager,
            order=self.order,
            amount=Decimal("500000"),
            method=Payment.METHOD_TRANSFER,
            request_key=uuid.uuid4().hex,
        )

        # Bàn giao thành công
        handover = handover_vehicle(
            actor=self.manager,
            order=self.order,
            recipient_name="Hoàng Thị Thanh Toán",
            notes="Xe rửa sạch trước khi giao",
        )
        self.assertIsNotNone(handover.pk)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, RepairOrder.STATUS_DELIVERED)

        # Bàn giao lần nữa -> lỗi đã bàn giao
        with self.assertRaises(BusinessError) as cm:
            handover_vehicle(
                actor=self.manager,
                order=self.order,
                recipient_name="Hoàng Thị Thanh Toán",
            )
        # Sẽ báo lỗi INVALID_STATUS vì order đã là DELIVERED, hoặc ALREADY_DELIVERED
        self.assertIn(cm.exception.code, ["INVALID_STATUS", "ALREADY_DELIVERED"])

    def test_total_due_only_includes_accepted_quotation_lines(self):
        """Kiểm tra tổng phải thu chỉ tính các dòng được khách duyệt, không tính dòng bỏ qua."""
        # Tạo thêm 1 xe khác để không trùng xe đang mở phiếu
        vehicle2 = Vehicle.objects.create(
            customer=self.customer,
            plate_normalized="30A-88877",
            brand="Toyota",
            model="Vios",
            manufacture_year=2020,
        )
        extra_item = CatalogItem.objects.create(
            code="SRV-WASH",
            name="Rửa xe cao cấp",
            kind=CatalogItem.KIND_SERVICE,
            unit="Lần",
            reference_price=Decimal("100000"),
            is_active=True,
        )

        order2 = receive_vehicle(
            actor=self.manager,
            vehicle_id=vehicle2.pk,
            received_odometer=10500,
            initial_condition="Tốt",
            request_text="Bảo dưỡng thêm",
        )
        quote2 = create_quotation(actor=self.manager, order=order2, kind=Quotation.KIND_BASE)
        line_a = add_quotation_line(
            actor=self.manager,
            quotation_id=quote2.pk,
            catalog_item_id=self.catalog_item.pk,
            quantity=1,
            unit_price=Decimal("500000"),
        )
        line_b = add_quotation_line(
            actor=self.manager,
            quotation_id=quote2.pk,
            catalog_item_id=extra_item.pk,
            quantity=1,
            unit_price=Decimal("100000"),
        )
        send_quotation(actor=self.manager, quotation_id=quote2.pk)

        # Khách chỉ duyệt line_a (500k), bỏ qua line_b (100k)
        decide_quotation(
            actor=self.cust_user,
            quotation_id=quote2.pk,
            decision="ACCEPTED",
            accepted_line_ids=[line_a.pk],
        )

        order2.refresh_from_db()
        # Tổng phải thu chỉ là 500.000, không phải 600.000
        due = _calc_total_due(order2)
        self.assertEqual(due, Decimal("500000"))

    def test_customer_deposit_30_percent_by_transfer_and_notifies_manager(self):
        """Khách hàng đặt cọc trước ~30% chuyển khoản (PENDING), quản lý xác nhận (CONFIRMED) mới tính vào đã thu."""
        self.assertEqual(calc_suggested_deposit(Decimal("500000"), 30), Decimal("150000"))

        deposit_payment = record_customer_deposit(
            actor=self.cust_user,
            order=self.order,
            request_key=uuid.uuid4().hex,
            note="COC RO-TEST 30%",
        )
        self.assertEqual(deposit_payment.amount, Decimal("150000"))
        self.assertEqual(deposit_payment.method, Payment.METHOD_TRANSFER)
        self.assertEqual(deposit_payment.payment_type, Payment.TYPE_DEPOSIT)
        self.assertEqual(deposit_payment.status, Payment.STATUS_PENDING)
        # Khi chưa được quản lý xác nhận thì chưa tính vào _calc_total_paid
        self.assertEqual(_calc_total_paid(self.order), Decimal("0"))

        # Kiểm tra thông báo gửi về cho quản lý
        mgr_notif = Notification.objects.filter(
            recipient=self.manager,
            title__icontains="150,000",
        ).first()
        self.assertIsNotNone(mgr_notif)

        # Quản lý xác nhận đã nhận cọc
        confirmed_dep = confirm_deposit(
            actor=self.manager,
            payment_id=deposit_payment.pk,
            decision=Payment.STATUS_CONFIRMED,
            note="Đã nhận Vietcombank",
        )
        self.assertEqual(confirmed_dep.status, Payment.STATUS_CONFIRMED)
        self.assertEqual(_calc_total_paid(self.order), Decimal("150000"))

        # Khi xe hoàn tất (READY), quản lý chỉ cần thu nốt 70% còn lại (350.000)
        self.order.status = RepairOrder.STATUS_READY
        self.order.save(update_fields=["status"])
        final_payment = record_payment(
            actor=self.manager,
            order=self.order,
            amount=Decimal("350000"),
            method=Payment.METHOD_TRANSFER,
            request_key=uuid.uuid4().hex,
        )
        self.assertEqual(final_payment.amount, Decimal("350000"))
        self.assertEqual(_calc_total_paid(self.order), Decimal("500000"))

    def test_cancel_order_refunds_deposit_automatically(self):
        """Hủy phiếu trước khi bắt đầu sửa chữa sẽ tự động chuyển tiền cọc sang trạng thái Đã hoàn cọc (REFUNDED)."""
        from workshop.services import cancel_order

        dep = record_customer_deposit(
            actor=self.cust_user,
            order=self.order,
            request_key=uuid.uuid4().hex,
            note="COC 30%",
        )
        confirm_deposit(actor=self.manager, payment_id=dep.pk, decision=Payment.STATUS_CONFIRMED)
        self.assertEqual(_calc_total_paid(self.order), Decimal("150000"))

        # Hủy phiếu khi chưa bắt đầu công việc REPAIR
        cancel_order(
            actor=self.manager,
            order_id=self.order.pk,
            cancel_reason="Khách đổi ý hoãn sửa xe",
        )
        dep.refresh_from_db()
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, RepairOrder.STATUS_CANCELLED)
        self.assertEqual(dep.status, Payment.STATUS_REFUNDED)
        self.assertEqual(_calc_total_paid(self.order), Decimal("0"))

    def test_handover_sends_pdf_invoice_email_to_customer(self):
        """Hoàn tất bàn giao xe tự động gửi email đính kèm file hóa đơn PDF hợp lệ cho khách hàng."""
        from django.core import mail

        self.order.status = RepairOrder.STATUS_READY
        self.order.save(update_fields=["status"])
        record_payment(
            actor=self.manager,
            order=self.order,
            amount=Decimal("500000"),
            method=Payment.METHOD_TRANSFER,
            request_key=uuid.uuid4().hex,
        )

        mail.outbox.clear()
        handover_vehicle(
            actor=self.manager,
            order=self.order,
            recipient_name="Hoàng Thị Thanh Toán",
            notes="Đã kiểm tra đầy đủ trước khi giao xe",
        )

        self.assertEqual(len(mail.outbox), 1)
        sent = mail.outbox[0]
        self.assertEqual(sent.to, [self.cust_user.email])
        self.assertIn(self.order.code, sent.subject)
        self.assertEqual(len(sent.attachments), 1)

        filename, content, mimetype = sent.attachments[0]
        self.assertTrue(filename.startswith(f"HoaDon_{self.order.code}"))
        self.assertTrue(filename.endswith(".pdf"))
        self.assertEqual(mimetype, "application/pdf")
        self.assertTrue(content.startswith(b"%PDF-"))
        self.assertGreater(len(content), 1500)


