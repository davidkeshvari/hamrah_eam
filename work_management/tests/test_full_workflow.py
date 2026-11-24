from datetime import datetime

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from maintenance.models import WorkOrderTask
from organization.models import Organization, Site
from work_orders.models import WorkOrder, WorkOrderStatusHistory
from work_requests.models import (
    WorkRequest,
    WorkRequestStatusHistory,
)
from work_management.services import (
    WorkManagementService,
    WorkOrderTaskService,
    WorkRequestService,
)
User = get_user_model()


class FullWorkManagementWorkflowTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="full_workflow_user",
        )

        self.organization = Organization.objects.create(
            code="FULL-WF-ORG",
            name="Full Workflow Organization",
        )

        self.site = Site.objects.create(
            organization=self.organization,
            code="FULL-WF-SITE",
            name="Full Workflow Site",
        )

        self.request = WorkRequest.objects.create(
            request_number="WR-FULL-001",
            site=self.site,
            requested_by=self.user,
            title="تست کامل گردش کار",
            description="تست کامل چرخه درخواست تا بستن دستور کار",
            request_type=WorkRequest.RequestType.CORRECTIVE,
            priority=WorkRequest.Priority.NORMAL,
            status=WorkRequest.Status.NEW,
        )

    def test_full_request_to_work_order_to_completion_workflow(self):
        # ---------------------------------------------------------
        # 1. Create Work Request
        # ---------------------------------------------------------
        request = WorkRequest.objects.create(
            site=self.site,
            requested_by=self.user,
            title="Pump Failure",
            description="Pump requires corrective maintenance.",
            request_type=WorkRequest.RequestType.CORRECTIVE,
            priority=WorkRequest.Priority.NORMAL,
        )

        self.assertEqual(
            request.status,
            WorkRequest.Status.NEW,
        )

        # ---------------------------------------------------------
        # 2. Submit Work Request
        # ---------------------------------------------------------
        request = WorkRequestService.submit(
            request,
            self.user,
            comment="Request submitted for review.",
        )

        self.assertEqual(
            request.status,
            WorkRequest.Status.UNDER_REVIEW,
        )

        # ---------------------------------------------------------
        # 3. Approve Work Request
        # ---------------------------------------------------------
        request = WorkRequestService.approve(
            request,
            self.user,
            comment="Request approved.",
        )

        self.assertEqual(
            request.status,
            WorkRequest.Status.APPROVED,
        )

        # ---------------------------------------------------------
        # 4. Convert Request -> Work Order
        # ---------------------------------------------------------
        work_order = WorkManagementService.convert_request_to_work_order(
            request_id=request.id,
            actor=self.user,
        )

        request.refresh_from_db()
        work_order.refresh_from_db()

        self.assertEqual(
            request.status,
            WorkRequest.Status.CONVERTED,
        )

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.DRAFT,
        )

        self.assertEqual(
            work_order.source_request_id,
            request.id,
        )

        self.assertEqual(
            work_order.title,
            request.title,
        )

        self.assertEqual(
            work_order.description,
            request.description,
        )

        # ---------------------------------------------------------
        # 5. Plan Work Order
        # ---------------------------------------------------------
        work_order = WorkManagementService.plan_work_order(
            work_order_id=work_order.id,
            actor=self.user,
        )

        work_order.refresh_from_db()

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.PLANNED,
        )

        # ---------------------------------------------------------
        # 6. Release Work Order
        # ---------------------------------------------------------
        work_order = WorkManagementService.release_work_order(
            work_order_id=work_order.id,
            actor=self.user,
        )

        work_order.refresh_from_db()

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.RELEASED,
        )

        # ---------------------------------------------------------
        # 7. Start Work Order
        # ---------------------------------------------------------
        work_order = WorkManagementService.start_work_order(
            work_order_id=work_order.id,
            actor=self.user,
        )

        work_order.refresh_from_db()

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.IN_PROGRESS,
        )

        self.assertIsNotNone(
            work_order.actual_start,
        )

        # ---------------------------------------------------------
        # 8. Create Work Order Task
        # ---------------------------------------------------------
        task = WorkOrderTask.objects.create(
            work_order=work_order,
            sequence=1,
            title="Inspect and repair pump",
            description="Inspect pump and perform required repair.",
        )

        self.assertEqual(
            task.status,
            WorkOrderTask.Status.NOT_STARTED,
        )

        # ---------------------------------------------------------
        # 9. Start Task
        # ---------------------------------------------------------
        task = WorkOrderTaskService.start(
            task,
            self.user,
        )

        task.refresh_from_db()

        self.assertEqual(
            task.status,
            WorkOrderTask.Status.IN_PROGRESS,
        )

        self.assertIsNotNone(
            task.actual_start,
        )

        # ---------------------------------------------------------
        # 10. Complete Task
        # ---------------------------------------------------------
        task = WorkOrderTaskService.complete(
            task,
            self.user,
            note="Pump repaired successfully.",
        )

        task.refresh_from_db()

        self.assertEqual(
            task.status,
            WorkOrderTask.Status.COMPLETED,
        )

        self.assertEqual(
            task.completed_by_id,
            self.user.id,
        )

        self.assertIsNotNone(
            task.completed_at,
        )

        self.assertIsNotNone(
            task.actual_end,
        )

        self.assertEqual(
            task.completion_note,
            "Pump repaired successfully.",
        )

        # ---------------------------------------------------------
        # 11. Complete Work Order
        # ---------------------------------------------------------
        work_order = WorkManagementService.complete_work_order(
            work_order_id=work_order.id,
            actor=self.user,
        )

        work_order.refresh_from_db()

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.COMPLETED,
        )

        self.assertIsNotNone(
            work_order.actual_end,
        )

        # ---------------------------------------------------------
        # 12. Close Work Order
        # ---------------------------------------------------------
        work_order = WorkManagementService.close_work_order(
            work_order_id=work_order.id,
            actor=self.user,
        )

        work_order.refresh_from_db()

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.CLOSED,
        )

        # ---------------------------------------------------------
        # 13. Verify Work Request History
        # ---------------------------------------------------------
        request_history = (
            WorkRequestStatusHistory.objects
            .filter(work_request=request)
            .order_by("created_at")
        )

        self.assertEqual(
            request_history.count(),
            3,
        )

        self.assertEqual(
            list(
                request_history.values_list(
                    "from_status",
                    "to_status",
                )
            ),
            [
                (
                    WorkRequest.Status.NEW,
                    WorkRequest.Status.UNDER_REVIEW,
                ),
                (
                    WorkRequest.Status.UNDER_REVIEW,
                    WorkRequest.Status.APPROVED,
                ),
                (
                    WorkRequest.Status.APPROVED,
                    WorkRequest.Status.CONVERTED,
                ),
            ],
        )

        # ---------------------------------------------------------
        # 14. Verify Work Order History
        # ---------------------------------------------------------
        work_order_history = (
            WorkOrderStatusHistory.objects
            .filter(work_order=work_order)
            .order_by("created_at")
        )

        self.assertEqual(
            work_order_history.count(),
            6,
        )

        self.assertEqual(
            list(
                work_order_history.values_list(
                    "from_status",
                    "to_status",
                )
            ),
            [
                (
                    "",
                    WorkOrder.Status.DRAFT,
                ),
                (
                    WorkOrder.Status.DRAFT,
                    WorkOrder.Status.PLANNED,
                ),
                (
                    WorkOrder.Status.PLANNED,
                    WorkOrder.Status.RELEASED,
                ),
                (
                    WorkOrder.Status.RELEASED,
                    WorkOrder.Status.IN_PROGRESS,
                ),
                (
                    WorkOrder.Status.IN_PROGRESS,
                    WorkOrder.Status.COMPLETED,
                ),
                (
                    WorkOrder.Status.COMPLETED,
                    WorkOrder.Status.CLOSED,
                ),
            ],
        )

        # ---------------------------------------------------------
        # 15. Verify Task belongs to Work Order
        # ---------------------------------------------------------
        self.assertEqual(
            task.work_order_id,
            work_order.id,
        )

        self.assertEqual(
            work_order.tasks.count(),
            1,
        )