"""
workshop/tests.py – Unit tests cho G2 & G3 (US-10, 11, 12, 15, 18, 23).
"""

from datetime import timedelta
from decimal import Decimal
from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from appointments.models import Appointment, AppointmentSlot
from catalog.models import CatalogItem
from customers.models import CustomerProfile, Vehicle
from garage_management.api_utils import BusinessError
from workshop.models import InspectionResult, RepairOrder, TaskAssignment, WorkTask
from workshop.services import (
    assign_task,
    cancel_order,
    complete_task,
    receive_vehicle,
    record_completion_check,
    save_inspection_result,
    start_task,
)


class WorkshopTests(TestCase):
    def setUp(self):
        # Users
        self.manager = User.objects.create_user(
            email="manager1@test.com",
            full_name="Quản lý Xưởng",
            phone="0901000010",
            password="Password123@",
            role=User.ROLE_MANAGER,
        )
        self.tech1 = User.objects.create_user(
            email="tech1@test.com",
            full_name="Kỹ thuật viên 1",
            phone="0901000011",
            password="Password123@",
            role=User.ROLE_TECHNICIAN,
        )
        self.tech2 = User.objects.create_user(
            email="tech2@test.com",
            full_name="Kỹ thuật viên 2",
            phone="0901000012",
            password="Password123@",
            role=User.ROLE_TECHNICIAN,
        )
        self.cust_user = User.objects.create_user(
            email="customer1@test.com",
            full_name="Trần Văn Khách",
            phone="0901000013",
            password="Password123@",
            role=User.ROLE_CUSTOMER,
        )
        self.customer = CustomerProfile.objects.create(
            user=self.cust_user,
            full_name="Trần Văn Khách",
            phone="0901000013",
        )
        self.vehicle = Vehicle.objects.create(
            customer=self.customer,
            plate_normalized="30E-88888",
            brand="Mazda",
            model="CX-5",
            manufacture_year=2020,
        )

    def test_receive_vehicle_walkin(self):
        """US-10: Tiếp nhận xe vãng lai (tự tạo khách & xe)."""
        walkin_data = {
            "plate_raw": "51G-123.99",
            "full_name": "Lê Vãng Lai",
            "phone": "0988776655",
            "brand": "Hyundai",
            "model": "Accent",
            "manufacture_year": 2019,
        }
        order = receive_vehicle(
            actor=self.manager,
            customer_data=walkin_data,
            received_odometer=15000,
            initial_condition="Trầy xước cản trước",
            request_text="Bảo dưỡng 15.000 km",
        )
        self.assertIsNotNone(order.pk)
        self.assertTrue(order.code.startswith("RO-"))
        self.assertEqual(order.status, RepairOrder.STATUS_RECEIVED)
        self.assertEqual(order.vehicle.plate_normalized, "51G12399")
        self.assertEqual(order.customer.full_name, "Lê Vãng Lai")

        # Kiểm tra tự động sinh task INSPECTION
        inspection_task = order.tasks.filter(kind=WorkTask.KIND_INSPECTION).first()
        self.assertIsNotNone(inspection_task)
        self.assertEqual(inspection_task.status, WorkTask.STATUS_TODO)

    def test_receive_vehicle_duplicate_open_order_rejected(self):
        """US-10: Chặn tiếp nhận nếu xe đang có phiếu chưa hoàn tất."""
        receive_vehicle(
            actor=self.manager,
            vehicle_id=self.vehicle.pk,
            received_odometer=30000,
            initial_condition="Bình thường",
            request_text="Kiểm tra máy",
        )
        with self.assertRaises(BusinessError) as cm:
            receive_vehicle(
                actor=self.manager,
                vehicle_id=self.vehicle.pk,
                received_odometer=30050,
                initial_condition="Bình thường",
                request_text="Tiếp tục bảo dưỡng",
            )
        self.assertEqual(cm.exception.code, "ORDER_ALREADY_OPEN")

    def test_assign_task(self):
        """US-11: Phân công kỹ thuật viên."""
        order = receive_vehicle(
            actor=self.manager,
            vehicle_id=self.vehicle.pk,
            received_odometer=30000,
            initial_condition="Bình thường",
            request_text="Kiểm tra xe",
        )
        task = order.tasks.first()
        assignment = assign_task(
            actor=self.manager,
            task_id=task.pk,
            technician_id=self.tech1.pk,
            reason="Phân công kiểm tra ban đầu",
        )
        self.assertEqual(assignment.technician, self.tech1)
        self.assertIsNone(assignment.ended_at)

        # Phân công lại cho tech2
        assignment2 = assign_task(
            actor=self.manager,
            task_id=task.pk,
            technician_id=self.tech2.pk,
            reason="Đổi kỹ thuật viên",
        )
        assignment.refresh_from_db()
        self.assertIsNotNone(assignment.ended_at)
        self.assertEqual(assignment2.technician, self.tech2)

    def test_inspection_completion(self):
        """US-12: Lưu kết quả kiểm tra -> task DONE, order WAITING_APPROVAL."""
        order = receive_vehicle(
            actor=self.manager,
            vehicle_id=self.vehicle.pk,
            received_odometer=30000,
            initial_condition="Bình thường",
            request_text="Kiểm tra định kỳ",
        )
        task = order.tasks.first()
        assign_task(actor=self.manager, task_id=task.pk, technician_id=self.tech1.pk)

        save_inspection_result(
            actor=self.tech1,
            task_id=task.pk,
            symptoms="Đèn báo phanh sáng",
            findings="Má phanh trước mòn quá mức",
            recommendations="Thay má phanh trước",
        )

        task.refresh_from_db()
        order.refresh_from_db()
        self.assertEqual(task.status, WorkTask.STATUS_DONE)
        self.assertEqual(order.status, RepairOrder.STATUS_WAITING_APPROVAL)
        self.assertTrue(InspectionResult.objects.filter(task=task).exists())

    def test_cancel_order_before_repair(self):
        """US-23: Hủy đơn tiếp nhận trước khi sửa chữa."""
        order = receive_vehicle(
            actor=self.manager,
            vehicle_id=self.vehicle.pk,
            received_odometer=30000,
            initial_condition="Bình thường",
            request_text="Kiểm tra định kỳ",
        )
        # Hủy thành công khi mới RECEIVED
        cancel_order(actor=self.manager, order_id=order.pk, cancel_reason="Khách đổi ý muốn sửa chỗ khác")
        order.refresh_from_db()
        self.assertEqual(order.status, RepairOrder.STATUS_CANCELLED)
        self.assertEqual(order.cancel_reason, "Khách đổi ý muốn sửa chỗ khác")

    def test_cancel_order_blocked_when_repair_started(self):
        """US-23: Không thể hủy đơn khi đã có công việc sửa chữa bắt đầu."""
        order = receive_vehicle(
            actor=self.manager,
            vehicle_id=self.vehicle.pk,
            received_odometer=30000,
            initial_condition="Bình thường",
            request_text="Kiểm tra xe",
        )
        repair_task = WorkTask.objects.create(
            order=order,
            kind=WorkTask.KIND_REPAIR,
            description="Thay dầu động cơ",
            status=WorkTask.STATUS_TODO,
        )
        assign_task(actor=self.manager, task_id=repair_task.pk, technician_id=self.tech1.pk)
        start_task(actor=self.tech1, task_id=repair_task.pk)

        with self.assertRaises(BusinessError) as cm:
            cancel_order(actor=self.manager, order_id=order.pk, cancel_reason="Muốn hủy")
        self.assertEqual(cm.exception.code, "REPAIR_STARTED")

    def test_repair_completion_and_quality_check(self):
        """US-15 & US-18: Hoàn thành sửa chữa và kiểm tra KCS."""
        order = receive_vehicle(
            actor=self.manager,
            vehicle_id=self.vehicle.pk,
            received_odometer=30000,
            initial_condition="Bình thường",
            request_text="Bảo dưỡng",
        )
        # Đóng task inspection
        insp_task = order.tasks.first()
        assign_task(actor=self.manager, task_id=insp_task.pk, technician_id=self.tech1.pk)
        save_inspection_result(
            actor=self.tech1,
            task_id=insp_task.pk,
            symptoms="Bình thường",
            findings="Bình thường",
            recommendations="Thay nhớt",
        )

        # Tạo repair task
        repair_task = WorkTask.objects.create(
            order=order,
            kind=WorkTask.KIND_REPAIR,
            description="Thay nhớt máy",
            status=WorkTask.STATUS_TODO,
        )
        assign_task(actor=self.manager, task_id=repair_task.pk, technician_id=self.tech1.pk)

        # Bắt đầu làm -> order REPAIRING
        start_task(actor=self.tech1, task_id=repair_task.pk)
        order.refresh_from_db()
        self.assertEqual(order.status, RepairOrder.STATUS_REPAIRING)

        # Hoàn thành -> order AWAITING_CHECK
        complete_task(actor=self.tech1, task_id=repair_task.pk, result="Đã thay xong nhớt Castrol 4L")
        order.refresh_from_db()
        self.assertEqual(order.status, RepairOrder.STATUS_AWAITING_CHECK)

        # KCS FAIL -> quay lại REPAIRING
        check_fail = record_completion_check(
            actor=self.manager,
            order_id=order.pk,
            result="FAIL",
            notes="Chưa siết chặt ốc xả nhớt, cần siết lại",
        )
        order.refresh_from_db()
        self.assertEqual(order.status, RepairOrder.STATUS_REPAIRING)
        self.assertEqual(check_fail.result, "FAIL")

        # KCS PASS -> chuyển sang READY
        # Đặt lại order AWAITING_CHECK để check lại
        order.status = RepairOrder.STATUS_AWAITING_CHECK
        order.save(update_fields=["status"])
        check_pass = record_completion_check(
            actor=self.manager,
            order_id=order.pk,
            result="PASS",
            notes="Đã siết đúng lực, máy êm, sạch sẽ",
        )
        order.refresh_from_db()
        self.assertEqual(order.status, RepairOrder.STATUS_READY)
        self.assertEqual(check_pass.result, "PASS")

    def test_receive_vehicle_with_technician(self):
        """Tiếp nhận xe đồng thời phân công KTV kiểm tra ban đầu."""
        order = receive_vehicle(
            actor=self.manager,
            vehicle_id=self.vehicle.pk,
            received_odometer=35000,
            initial_condition="Máy gầm ổn định",
            request_text="Bảo dưỡng 35k km",
            technician_id=self.tech1.pk,
        )
        task = order.tasks.first()
        self.assertIsNotNone(task.current_assignment)
        self.assertEqual(task.current_assignment.technician, self.tech1)
        self.assertIn(self.tech1, order.current_technicians)

    def test_assign_task_view_order_wide(self):
        """Phân công KTV cho toàn bộ công việc mở của phiếu."""
        from django.urls import reverse
        order = receive_vehicle(
            actor=self.manager,
            vehicle_id=self.vehicle.pk,
            received_odometer=40000,
            initial_condition="Xe sạch",
            request_text="Kiểm tra tổng quát",
        )
        # Tạo thêm 1 task REPAIR
        task_repair = WorkTask.objects.create(
            order=order,
            kind=WorkTask.KIND_REPAIR,
            description="Thay lọc gió động cơ",
            status=WorkTask.STATUS_TODO,
        )

        self.client.force_login(self.manager)
        response = self.client.post(
            reverse("workshop:assign_task", kwargs={"pk": order.pk}),
            {"task_id": "all", "technician_id": self.tech2.pk, "reason": "Giao toàn phiếu"}
        )
        self.assertEqual(response.status_code, 302)

        # Kiểm tra cả 2 tasks đều được giao cho tech2
        for t in order.tasks.all():
            self.assertEqual(t.current_assignment.technician, self.tech2)
        self.assertIn(self.tech2, order.current_technicians)

