from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from datetime import timedelta
from django.utils import timezone
from organization.models import Organization, Site
from work_orders.models import WorkOrder
from work_management.services import WorkManagementService, WorkOrderService

User = get_user_model()


class WorkOrderLifecycleServiceTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="work_management_test_user",
        )

        self.organization = Organization.objects.create(
            code="WM-TEST-ORG",
            name="Work Management Test Organization",
        )

        self.site = Site.objects.create(
            organization=self.organization,
            code="WM-TEST-SITE",
            name="Work Management Test Site",
        )

    def create_work_order(self):
        return WorkOrder.objects.create(
            site=self.site,
            title="Work Management Lifecycle Test",
            description="Lifecycle service test work order",
            created_by=self.user,
            status=WorkOrder.Status.DRAFT,
        )

    def move_to_in_progress(self, work_order):
        WorkOrderService.approve(
            work_order,
            self.user,
        )

        WorkOrderService.release(
            work_order,
            self.user,
        )

        WorkOrderService.start(
            work_order,
            self.user,
        )

        work_order.refresh_from_db()

        return work_order

    def test_invalid_transition_is_rejected(self):
        work_order = self.create_work_order()

        with self.assertRaises(ValidationError):
            WorkOrderService.start(
                work_order,
                self.user,
            )

    def test_draft_can_be_planned(self):
        work_order = self.create_work_order()

        WorkOrderService.approve(
            work_order,
            self.user,
        )

        work_order.refresh_from_db()

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.PLANNED,
        )

    def test_planned_can_be_released(self):
        work_order = self.create_work_order()

        WorkOrderService.approve(
            work_order,
            self.user,
        )

        WorkOrderService.release(
            work_order,
            self.user,
        )

        work_order.refresh_from_db()

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.RELEASED,
        )

    def test_released_can_start(self):
        work_order = self.create_work_order()

        self.move_to_in_progress(work_order)

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.IN_PROGRESS,
        )

        self.assertIsNotNone(
            work_order.actual_start,
        )

    def test_in_progress_can_be_held(self):
        work_order = self.create_work_order()

        self.move_to_in_progress(work_order)

        WorkOrderService.hold(
            work_order,
            self.user,
            comment="Test temporary hold",
        )

        work_order.refresh_from_db()

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.ON_HOLD,
        )

    def test_on_hold_can_resume(self):
        work_order = self.create_work_order()

        self.move_to_in_progress(work_order)

        WorkOrderService.hold(
            work_order,
            self.user,
            comment="Test temporary hold",
        )

        WorkOrderService.resume(
            work_order,
            self.user,
        )

        work_order.refresh_from_db()

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.IN_PROGRESS,
        )

    def test_in_progress_can_be_completed(self):
        work_order = self.create_work_order()

        self.move_to_in_progress(work_order)

        WorkOrderService.complete(
            work_order,
            self.user,
        )

        work_order.refresh_from_db()

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.COMPLETED,
        )

        self.assertIsNotNone(
            work_order.actual_end,
        )

    def test_completed_can_be_closed(self):
        work_order = self.create_work_order()

        self.move_to_in_progress(work_order)

        WorkOrderService.complete(
            work_order,
            self.user,
        )

        WorkOrderService.close(
            work_order,
            self.user,
        )

        work_order.refresh_from_db()

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.CLOSED,
        )

    def test_in_progress_can_be_cancelled(self):
        work_order = self.create_work_order()

        self.move_to_in_progress(work_order)

        WorkOrderService.cancel(
            work_order,
            self.user,
            reason="Test cancellation",
        )

        work_order.refresh_from_db()

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.CANCELLED,
        )

    def test_plan_work_order_rolls_back_dates_when_approval_fails(self):
        work_order = self.create_work_order()

        WorkOrderService.change_status(
            work_order,
            WorkOrder.Status.CANCELLED,
            self.user,
        )

        planned_start = timezone.now()
        planned_end = planned_start + timedelta(hours=2)

        with self.assertRaises(ValidationError):
            WorkManagementService.plan_work_order(
                work_order_id=work_order.id,
                actor=self.user,
                planned_start=planned_start,
                planned_end=planned_end,
            )

        work_order.refresh_from_db()

        self.assertIsNone(work_order.planned_start)
        self.assertIsNone(work_order.planned_end)
        self.assertEqual(
            work_order.status,
            WorkOrder.Status.CANCELLED,
        )