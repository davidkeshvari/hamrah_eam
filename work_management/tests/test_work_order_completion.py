from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase

from maintenance.models import WorkOrderTask
from organization.models import Organization, Site
from work_management.services import WorkOrderService
from work_orders.models import WorkOrder
from django.utils import timezone

User = get_user_model()


class WorkOrderCompletionTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="wo_completion_user",
        )

        self.organization = Organization.objects.create(
            code="WO-COMP-ORG",
            name="WO Completion Organization",
        )

        self.site = Site.objects.create(
            organization=self.organization,
            code="WO-COMP-SITE",
            name="WO Completion Site",
        )

    def create_work_order(
        self,
        status=WorkOrder.Status.IN_PROGRESS,
    ):
        return WorkOrder.objects.create(
            site=self.site,
            title="Completion Test Work Order",
            description="Work order completion test",
            created_by=self.user,
            status=status,
        )

    def create_task(
        self,
        work_order,
        status=WorkOrderTask.Status.NOT_STARTED,
        sequence=1,
    ):
        return WorkOrderTask.objects.create(
            work_order=work_order,
            sequence=sequence,
            title=f"Task {sequence}",
            description=f"Task {sequence} description",
            status=status,
        )

    def test_cannot_complete_when_task_is_not_started(self):
        work_order = self.create_work_order()

        self.create_task(
            work_order,
            status=WorkOrderTask.Status.NOT_STARTED,
        )

        with self.assertRaises(ValidationError):
            WorkOrderService.complete(
                work_order,
                self.user,
            )

        work_order.refresh_from_db()

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.IN_PROGRESS,
        )

    def test_cannot_complete_when_task_is_in_progress(self):
        work_order = self.create_work_order()

        self.create_task(
            work_order,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        with self.assertRaises(ValidationError):
            WorkOrderService.complete(
                work_order,
                self.user,
            )

        work_order.refresh_from_db()

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.IN_PROGRESS,
        )

    def test_cannot_complete_when_task_is_paused(self):
        work_order = self.create_work_order()

        self.create_task(
            work_order,
            status=WorkOrderTask.Status.PAUSED,
        )

        with self.assertRaises(ValidationError):
            WorkOrderService.complete(
                work_order,
                self.user,
            )

        work_order.refresh_from_db()

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.IN_PROGRESS,
        )

    def test_can_complete_when_all_tasks_are_completed(self):
        work_order = self.create_work_order()
        work_order.actual_start = timezone.now()
        work_order.save(update_fields=["actual_start"])

        self.create_task(
            work_order,
            status=WorkOrderTask.Status.COMPLETED,
        )

        WorkOrderService.complete(
            work_order,
            self.user,
        )

        work_order.refresh_from_db()

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.COMPLETED,
        )

        self.assertIsNotNone(work_order.actual_end)

    def test_can_complete_when_all_tasks_are_skipped(self):
        work_order = self.create_work_order()
        work_order.actual_start = timezone.now()
        work_order.save(update_fields=["actual_start"])
        self.create_task(
            work_order,
            status=WorkOrderTask.Status.SKIPPED,
        )

        WorkOrderService.complete(
            work_order,
            self.user,
        )

        work_order.refresh_from_db()

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.COMPLETED,
        )

        self.assertIsNotNone(work_order.actual_end)

    def test_can_complete_with_mixed_completed_and_skipped_tasks(self):
        work_order = self.create_work_order()
        work_order.actual_start = timezone.now()
        work_order.save(update_fields=["actual_start"])
        self.create_task(
            work_order,
            status=WorkOrderTask.Status.COMPLETED,
            sequence=1,
        )

        self.create_task(
            work_order,
            status=WorkOrderTask.Status.SKIPPED,
            sequence=2,
        )

        WorkOrderService.complete(
            work_order,
            self.user,
        )

        work_order.refresh_from_db()

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.COMPLETED,
        )

    def test_cannot_complete_when_any_task_is_incomplete(self):
        work_order = self.create_work_order()

        self.create_task(
            work_order,
            status=WorkOrderTask.Status.COMPLETED,
            sequence=1,
        )

        self.create_task(
            work_order,
            status=WorkOrderTask.Status.NOT_STARTED,
            sequence=2,
        )

        with self.assertRaises(ValidationError):
            WorkOrderService.complete(
                work_order,
                self.user,
            )

        work_order.refresh_from_db()

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.IN_PROGRESS,
        )

    def test_can_complete_work_order_without_tasks(self):
        work_order = self.create_work_order()
        work_order.actual_start = timezone.now()
        work_order.save(update_fields=["actual_start"])
        WorkOrderService.complete(
            work_order,
            self.user,
        )

        work_order.refresh_from_db()

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.COMPLETED,
        )

        self.assertIsNotNone(work_order.actual_end)

    def test_cannot_complete_without_actual_start(self):
        work_order = self.create_work_order()

        with self.assertRaises(ValidationError):
            WorkOrderService.complete(
                work_order,
                self.user,
            )

        work_order.refresh_from_db()

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.IN_PROGRESS,
        )

        self.assertIsNone(work_order.actual_start)
        self.assertIsNone(work_order.actual_end)    