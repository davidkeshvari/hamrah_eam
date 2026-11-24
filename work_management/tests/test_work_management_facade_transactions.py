from datetime import datetime
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from unittest.mock import patch

from organization.models import Organization, Site
from work_management.services import WorkManagementService
from work_orders.models import WorkOrder


User = get_user_model()


class WorkManagementFacadeTransactionTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="wm_facade_transaction_user",
        )

        self.organization = Organization.objects.create(
            code="WM-TX-ORG",
            name="Work Management Transaction Organization",
        )

        self.site = Site.objects.create(
            organization=self.organization,
            code="WM-TX-SITE",
            name="Work Management Transaction Site",
        )

    def create_work_order(self, status):
        return WorkOrder.objects.create(
            site=self.site,
            title="Facade Transaction Test",
            description="Facade transaction rollback test",
            created_by=self.user,
            status=status,
        )

    def test_plan_work_order_rolls_back_when_history_creation_fails(self):
        work_order = self.create_work_order(
            WorkOrder.Status.DRAFT
        )

        original_status = work_order.status
        original_planned_start = work_order.planned_start
        original_planned_end = work_order.planned_end

        planned_start = timezone.make_aware(
            datetime(2026, 12, 1, 8, 0)
        )
        planned_end = timezone.make_aware(
            datetime(2026, 12, 1, 16, 0)
        )

        with patch(
            "work_management.services.WorkOrderStatusHistory.objects.create",
            side_effect=RuntimeError("history creation failed"),
        ):
            with self.assertRaises(RuntimeError):
                WorkManagementService.plan_work_order(
                    work_order_id=work_order.id,
                    actor=self.user,
                    planned_start=planned_start,
                    planned_end=planned_end,
                )

        work_order.refresh_from_db()

        self.assertEqual(
            work_order.status,
            original_status,
        )
        self.assertEqual(
            work_order.planned_start,
            original_planned_start,
        )
        self.assertEqual(
            work_order.planned_end,
            original_planned_end,
        )

    def test_release_work_order_rolls_back_when_history_creation_fails(self):
        work_order = self.create_work_order(
            WorkOrder.Status.PLANNED
        )

        with patch(
            "work_management.services.WorkOrderStatusHistory.objects.create",
            side_effect=RuntimeError("history creation failed"),
        ):
            with self.assertRaises(RuntimeError):
                WorkManagementService.release_work_order(
                    work_order_id=work_order.id,
                    actor=self.user,
                )

        work_order.refresh_from_db()

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.PLANNED,
        )

    def test_start_work_order_rolls_back_when_history_creation_fails(self):
        work_order = self.create_work_order(
            WorkOrder.Status.RELEASED
        )

        self.assertIsNone(work_order.actual_start)

        with patch(
            "work_management.services.WorkOrderStatusHistory.objects.create",
            side_effect=RuntimeError("history creation failed"),
        ):
            with self.assertRaises(RuntimeError):
                WorkManagementService.start_work_order(
                    work_order_id=work_order.id,
                    actor=self.user,
                )

        work_order.refresh_from_db()

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.RELEASED,
        )
        self.assertIsNone(
            work_order.actual_start,
        )

    def test_complete_work_order_rolls_back_when_history_creation_fails(self):
        work_order = self.create_work_order(
            WorkOrder.Status.IN_PROGRESS
        )
        work_order.actual_start = timezone.now()
        work_order.save(update_fields=["actual_start"])
        self.assertIsNone(work_order.actual_end)

        with patch(
            "work_management.services.WorkOrderStatusHistory.objects.create",
            side_effect=RuntimeError("history creation failed"),
        ):
            with self.assertRaises(RuntimeError):
                WorkManagementService.complete_work_order(
                    work_order_id=work_order.id,
                    actor=self.user,
                )

        work_order.refresh_from_db()

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.IN_PROGRESS,
        )
        self.assertIsNone(
            work_order.actual_end,
        )

    def test_close_work_order_rolls_back_when_history_creation_fails(self):
        work_order = self.create_work_order(
            WorkOrder.Status.COMPLETED
        )

        with patch(
            "work_management.services.WorkOrderStatusHistory.objects.create",
            side_effect=RuntimeError("history creation failed"),
        ):
            with self.assertRaises(RuntimeError):
                WorkManagementService.close_work_order(
                    work_order_id=work_order.id,
                    actor=self.user,
                )

        work_order.refresh_from_db()

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.COMPLETED,
        )