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

    def test_save_inspection_result_with_proposed_items(self):
        """US-11: Lưu kết quả kiểm tra kèm đề xuất dịch vụ bắt buộc và tự chọn."""
        from catalog.models import CatalogItem
        order = receive_vehicle(
            actor=self.manager,
            vehicle_id=self.vehicle.pk,
            received_odometer=55000,
            initial_condition="Phanh yếu",
            request_text="Kiểm tra hệ thống phanh",
        )
        task = order.tasks.filter(kind=WorkTask.KIND_INSPECTION).first()
        assign_task(actor=self.manager, task_id=task.pk, technician_id=self.tech1.pk)

        # Tạo catalog items để đề xuất
        part_brake = CatalogItem.objects.create(
            code="PRT-BRAKE-PAD",
            name="Má phanh trước",
            kind=CatalogItem.KIND_PART,
            unit="Bộ",
            reference_price=Decimal("350000"),
            is_active=True,
        )
        svc_brake = CatalogItem.objects.create(
            code="SRV-BRAKE",
            name="Công thay má phanh",
            kind=CatalogItem.KIND_SERVICE,
            unit="Lần",
            reference_price=Decimal("80000"),
            is_active=True,
        )

        proposed_items = [
            {
                "item_id": part_brake.pk,
                "code": part_brake.code,
                "name": part_brake.name,
                "kind": part_brake.kind,
                "unit": part_brake.unit,
                "reference_price": str(part_brake.reference_price),
                "quantity": 1,
                "is_mandatory": True,   # Lỗi bắt buộc sửa
                "note": "Mòn rách, cần thay ngay",
            },
            {
                "item_id": svc_brake.pk,
                "code": svc_brake.code,
                "name": svc_brake.name,
                "kind": svc_brake.kind,
                "unit": svc_brake.unit,
                "reference_price": str(svc_brake.reference_price),
                "quantity": 1,
                "is_mandatory": False,  # Dịch vụ đi kèm – tự chọn
                "note": "",
            },
        ]

        saved_task = save_inspection_result(
            actor=self.tech1,
            task_id=task.pk,
            symptoms="Bàn đạp phanh cứng, xe dừng chậm",
            findings="Má phanh trước mòn 90%, dầu phanh thấp",
            recommendations="Thay má phanh trước, bơm dầu phanh",
            proposed_items=proposed_items,
        )

        # Kiểm tra lưu đúng proposed_items trên InspectionResult
        insp_result = saved_task.inspection_result
        self.assertIsNotNone(insp_result.proposed_items)
        self.assertEqual(len(insp_result.proposed_items), 2)

        mandatory_items = [p for p in insp_result.proposed_items if p["is_mandatory"]]
        optional_items  = [p for p in insp_result.proposed_items if not p["is_mandatory"]]
        self.assertEqual(len(mandatory_items), 1)
        self.assertEqual(len(optional_items), 1)
        self.assertEqual(mandatory_items[0]["item_id"], part_brake.pk)
        self.assertEqual(optional_items[0]["item_id"], svc_brake.pk)

    def test_save_inspection_result_no_proposed_items(self):
        """Lưu kết quả kiểm tra không có đề xuất – proposed_items là list rỗng."""
        order = receive_vehicle(
            actor=self.manager,
            vehicle_id=self.vehicle.pk,
            received_odometer=60000,
            initial_condition="Bình thường",
            request_text="Bảo dưỡng định kỳ",
        )
        task = order.tasks.filter(kind=WorkTask.KIND_INSPECTION).first()
        assign_task(actor=self.manager, task_id=task.pk, technician_id=self.tech1.pk)

        saved_task = save_inspection_result(
            actor=self.tech1,
            task_id=task.pk,
            symptoms="Xe chạy bình thường",
            findings="Các bộ phận trong giới hạn tiêu chuẩn",
            recommendations="Thay nhớt theo lịch",
        )

        self.assertIsNotNone(saved_task)
        # proposed_items mặc định là list rỗng khi không truyền
        self.assertEqual(saved_task.inspection_result.proposed_items, [])

    def test_ai_recommender_rule_based_fallback_and_endpoint(self):
        """Phương án C: Không có GEMINI_API_KEY -> tự động fallback về bộ luật nội bộ & endpoint hoạt động đúng."""
        import json
        from django.test import override_settings
        from django.urls import reverse
        from catalog.models import CatalogItem

        CatalogItem.objects.create(
            code="SVC-BRAKE", kind=CatalogItem.KIND_SERVICE,
            name="Bảo dưỡng & vệ sinh phanh 4 bánh", unit="Gói", reference_price=350000, is_mandatory=True,
        )
        CatalogItem.objects.create(
            code="PRT-PAD-FRONT", kind=CatalogItem.KIND_PART,
            name="Bộ má phanh trước Ceramic", unit="Bộ", reference_price=750000, is_mandatory=True,
        )
        order = receive_vehicle(
            actor=self.manager,
            vehicle_id=self.vehicle.pk,
            received_odometer=45000,
            initial_condition="Phanh kêu",
            request_text="Kiểm tra phanh",
        )
        task = order.tasks.filter(kind=WorkTask.KIND_INSPECTION).first()

        with override_settings(GEMINI_API_KEY=""):
            self.client.force_login(self.tech1)
            resp = self.client.post(
                reverse("workshop:inspection_suggest_items", args=[task.pk]),
                data=json.dumps({
                    "symptoms": "Đạp phanh kêu rít",
                    "findings": "Má phanh trước mòn sát giới hạn",
                    "recommendations": "Vệ sinh phanh và thay má phanh trước",
                }),
                content_type="application/json",
            )
            self.assertEqual(resp.status_code, 200)
            payload = resp.json()
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["source"], "rule_based")
            codes = {s["code"] for s in payload["suggestions"]}
            self.assertIn("SVC-BRAKE", codes)
            self.assertIn("PRT-PAD-FRONT", codes)

    def test_ai_recommender_gemini_success_and_error_fallback(self):
        """Phương án C: Mock Gemini API thành công và mock lỗi mạng -> fallback an toàn."""
        import io
        import json
        import urllib.error
        from unittest.mock import patch
        from django.test import override_settings
        from catalog.models import CatalogItem
        from workshop.ai_recommender import suggest_items_from_inspection

        CatalogItem.objects.create(
            code="SVC-SPARK", kind=CatalogItem.KIND_SERVICE,
            name="Công thay bugi đánh lửa", unit="Lần", reference_price=100000, is_mandatory=True,
        )
        CatalogItem.objects.create(
            code="PRT-SPARK-IRIDIUM", kind=CatalogItem.KIND_PART,
            name="Bugi Iridium cao cấp", unit="Cái", reference_price=180000, is_mandatory=True,
        )

        mock_ai_body = json.dumps({
            "candidates": [{
                "content": {
                    "parts": [{
                        "text": json.dumps({
                            "summary": "Động cơ bỏ máy do bugi yếu.",
                            "suggestions": [
                                {"code": "SVC-SPARK", "quantity": 1, "is_mandatory": True, "reason": "Thay bộ bugi"},
                                {"code": "PRT-SPARK-IRIDIUM", "quantity": 4, "is_mandatory": True, "reason": "4 bugi đánh lửa mới"},
                                {"code": "INVALID-CODE", "quantity": 1, "is_mandatory": False, "reason": "Mã ảo phải bị lọc"},
                            ],
                        })
                    }]
                }
            }]
        }).encode("utf-8")

        class _FakeResp(io.BytesIO):
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False

        with override_settings(GEMINI_API_KEY="fake-test-key", GEMINI_MODEL="gemini-2.5-flash"):
            with patch("urllib.request.urlopen", return_value=_FakeResp(mock_ai_body)):
                res = suggest_items_from_inspection(
                    symptoms="Xe rung giật",
                    findings="Bugi đánh lửa yếu",
                    recommendations="Thay bugi",
                )
            self.assertEqual(res["source"], "gemini")
            self.assertEqual({s["code"] for s in res["suggestions"]}, {"SVC-SPARK", "PRT-SPARK-IRIDIUM"})
            bugi_item = next(s for s in res["suggestions"] if s["code"] == "PRT-SPARK-IRIDIUM")
            self.assertEqual(bugi_item["quantity"], 4)

            # Khi API lỗi mạng -> tự động fallback về rule_based
            with patch("urllib.request.urlopen", side_effect=urllib.error.URLError("offline")):
                res_fb = suggest_items_from_inspection(
                    symptoms="Xe rung giật",
                    findings="Bugi đánh lửa yếu",
                    recommendations="Thay bugi",
                )
            self.assertEqual(res_fb["source"], "rule_based")
            self.assertIn("SVC-SPARK", {s["code"] for s in res_fb["suggestions"]})

    def test_bulk_complete_tasks_for_technician(self):
        """KTV tích chọn nhiều công việc REPAIR và hoàn thành cùng lúc -> chuyển phiếu sang AWAITING_CHECK."""
        from django.urls import reverse

        order = receive_vehicle(
            actor=self.manager,
            vehicle_id=self.vehicle.pk,
            received_odometer=50000,
            initial_condition="Bình thường",
            request_text="Bảo dưỡng tổng quát",
        )
        t1 = WorkTask.objects.create(
            order=order, kind=WorkTask.KIND_REPAIR,
            description="Thay nhớt động cơ", status=WorkTask.STATUS_TODO,
        )
        t2 = WorkTask.objects.create(
            order=order, kind=WorkTask.KIND_REPAIR,
            description="Vệ sinh phanh 4 bánh", status=WorkTask.STATUS_IN_PROGRESS,
        )
        assign_task(actor=self.manager, task_id=t1.pk, technician_id=self.tech1.pk)
        assign_task(actor=self.manager, task_id=t2.pk, technician_id=self.tech1.pk)

        self.client.force_login(self.tech1)
        resp = self.client.post(
            reverse("workshop:task_bulk_complete"),
            {
                "task_ids": [t1.pk, t2.pk],
                "result": "Đã hoàn thành cả 2 hạng mục",
                "next": reverse("workshop:task_list") + "?tab=done",
            },
        )
        self.assertRedirects(resp, reverse("workshop:task_list") + "?tab=done")
        t1.refresh_from_db()
        t2.refresh_from_db()
        order.refresh_from_db()
        self.assertEqual(t1.status, WorkTask.STATUS_DONE)
        self.assertEqual(t2.status, WorkTask.STATUS_DONE)
        self.assertEqual(t1.result, "Đã hoàn thành cả 2 hạng mục")
        self.assertEqual(order.status, RepairOrder.STATUS_AWAITING_CHECK)


