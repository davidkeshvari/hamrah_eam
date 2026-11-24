from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase

from organization.models import Organization, Site
from work_management.services import WorkManagementService
from work_orders.models import WorkOrder
from work_requests.models import WorkRequest


User = get_user_model()


class WorkManagementFacadeTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="wm_facade_test_user",
        )

        self.organization = Organization.objects.create(
            code="WM-FACADE-ORG",
            name="Work Management Facade Organization",
        )

        self.site = Site.objects.create(
            organization=self.organization,
            code="WM-FACADE-SITE",
            name="Work Management Facade Site",
        )

    def create_request(self):
        return WorkRequest.objects.create(
            site=self.site,
            requested_by=self.user,
            title="Facade Test Request",
            description="Facade lifecycle test",
            request_type=WorkRequest.RequestType.CORRECTIVE,
            priority=WorkRequest.Priority.MEDIUM,
            status=WorkRequest.Status.NEW,
        )

    def create_work_order(self):
        return WorkOrder.objects.create(
            site=self.site,
            title="Facade Test Work Order",
            description="Facade lifecycle test",
            created_by=self.user,
            status=WorkOrder.Status.DRAFT,
        )

    def test_plan_work_order_delegates_to_service(self):
        work_order = self.create_work_order()

        with patch(
            "work_management.services.WorkOrderService.approve"
        ) as mocked_approve:

            result = WorkManagementService.plan_work_order(
                work_order_id=work_order.id,
                actor=self.user,
            )

        mocked_approve.assert_called_once_with(
            work_order,
            self.user,
        )
        self.assertEqual(result, mocked_approve.return_value)

    def test_release_work_order_delegates_to_service(self):
        work_order = self.create_work_order()

        with patch(
            "work_management.services.WorkOrderService.release"
        ) as mocked_release:

            result = WorkManagementService.release_work_order(
                work_order_id=work_order.id,
                actor=self.user,
            )

        mocked_release.assert_called_once_with(
            work_order,
            self.user,
        )
        self.assertEqual(result, mocked_release.return_value)

    def test_start_work_order_delegates_to_service(self):
        work_order = self.create_work_order()

        with patch(
            "work_management.services.WorkOrderService.start"
        ) as mocked_start:

            result = WorkManagementService.start_work_order(
                work_order_id=work_order.id,
                actor=self.user,
            )

        mocked_start.assert_called_once_with(
            work_order,
            self.user,
        )
        self.assertEqual(result, mocked_start.return_value)

    def test_complete_work_order_delegates_to_service(self):
        work_order = self.create_work_order()

        with patch(
            "work_management.services.WorkOrderService.complete"
        ) as mocked_complete:

            result = WorkManagementService.complete_work_order(
                work_order_id=work_order.id,
                actor=self.user,
            )

        mocked_complete.assert_called_once_with(
            work_order,
            self.user,
        )
        self.assertEqual(result, mocked_complete.return_value)

    def test_close_work_order_delegates_to_service(self):
        work_order = self.create_work_order()

        with patch(
            "work_management.services.WorkOrderService.close"
        ) as mocked_close:

            result = WorkManagementService.close_work_order(
                work_order_id=work_order.id,
                actor=self.user,
            )

        mocked_close.assert_called_once_with(
            work_order,
            self.user,
        )
        self.assertEqual(result, mocked_close.return_value)

    def test_plan_work_order_missing_work_order_raises_error(self):
        with self.assertRaises(WorkOrder.DoesNotExist):
            WorkManagementService.plan_work_order(
                work_order_id=999999,
                actor=self.user,
            )

    def test_release_work_order_missing_work_order_raises_error(self):
        with self.assertRaises(WorkOrder.DoesNotExist):
            WorkManagementService.release_work_order(
                work_order_id=999999,
                actor=self.user,
            )

    def test_start_work_order_missing_work_order_raises_error(self):
        with self.assertRaises(WorkOrder.DoesNotExist):
            WorkManagementService.start_work_order(
                work_order_id=999999,
                actor=self.user,
            )

    def test_complete_work_order_missing_work_order_raises_error(self):
        with self.assertRaises(WorkOrder.DoesNotExist):
            WorkManagementService.complete_work_order(
                work_order_id=999999,
                actor=self.user,
            )

    def test_close_work_order_missing_work_order_raises_error(self):
        with self.assertRaises(WorkOrder.DoesNotExist):
            WorkManagementService.close_work_order(
                work_order_id=999999,
                actor=self.user,
            )