
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from identity.models import (
    UserDepartmentAssignment,
    UserSiteAccess,
)
from organization.models import (
    Organization,
    Site,
    Department,
)
from work_orders.models import (
    WorkOrder,
    WorkOrderStatusHistory,
    WorkOrderResponsibilityHistory,
)

User = get_user_model()


class WorkOrderCreateViewTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="view_test_user",
            password="test-password-123",
            is_active=True,
        )

        self.supervisor = User.objects.create_user(
            username="view_supervisor",
            password="test-password-123",
            is_active=True,
        )

        self.manager = User.objects.create_user(
            username="view_manager",
            password="test-password-123",
            is_active=True,
        )

        permission = Permission.objects.get(
            codename="add_workorder",
        )
        self.user.user_permissions.add(permission)

        self.organization = Organization.objects.create(
            code="VIEW-TEST-ORG",
            name="View Test Organization",
        )

        self.site = Site.objects.create(
            organization=self.organization,
            code="VIEW-TEST-SITE",
            name="View Test Site",
            is_active=True,
        )

        self.department = Department.objects.create(
            site=self.site,
            code="VIEW-MECH",
            name="View Mechanical",
            is_active=True,
        )

        for user in [
            self.user,
            self.supervisor,
            self.manager,
        ]:
            UserSiteAccess.objects.create(
                user=user,
                site=self.site,
                is_active=True,
            )

        now = timezone.now()

        UserDepartmentAssignment.objects.create(
            user=self.supervisor,
            department=self.department,
            role=UserDepartmentAssignment.Role.SUPERVISOR,
            is_primary=True,
            is_active=True,
            valid_from=now - timedelta(days=10),
        )

        UserDepartmentAssignment.objects.create(
            user=self.manager,
            department=self.department,
            role=UserDepartmentAssignment.Role.MANAGER,
            is_primary=True,
            is_active=True,
            valid_from=now - timedelta(days=10),
        )

        self.client.force_login(self.user)

        self.url = reverse(
            "work_management:work_order_create",
        )

    def get_valid_post_data(self):
        return {
            "site": str(self.site.pk),
            "equipment": "",
            "functional_location": "",
            "title": "View Integration Test Work Order",
            "description": "Testing real work order creation view",
            "work_type": WorkOrder.WorkType.CORRECTIVE,
            "priority": WorkOrder.Priority.NORMAL,
            "planned_start": "",
            "planned_end": "",
            "execution_department": str(self.department.pk),
            "maintenance_supervisor": str(self.supervisor.pk),
            "final_approver": str(self.manager.pk),
        }

    def test_post_creates_work_order_and_both_histories(self):
        response = self.client.post(
            self.url,
            self.get_valid_post_data(),
        )

        self.assertEqual(response.status_code, 302)

        work_order = WorkOrder.objects.get(
            title="View Integration Test Work Order",
        )

        self.assertEqual(
            work_order.created_by,
            self.user,
        )
        self.assertEqual(
            work_order.execution_department,
            self.department,
        )
        self.assertEqual(
            work_order.maintenance_supervisor,
            self.supervisor,
        )
        self.assertEqual(
            work_order.final_approver,
            self.manager,
        )

        self.assertTrue(
            WorkOrderStatusHistory.objects.filter(
                work_order=work_order,
                to_status=WorkOrder.Status.DRAFT,
            ).exists()
        )

        self.assertTrue(
            WorkOrderResponsibilityHistory.objects.filter(
                work_order=work_order,
                new_execution_department=self.department,
                new_maintenance_supervisor=self.supervisor,
                new_final_approver=self.manager,
            ).exists()
        )

    @patch(
        "work_orders.services.WorkOrderResponsibilityHistory.objects.create",
        autospec=True,
        side_effect=RuntimeError("History creation failed"),
    )
    def test_post_rolls_back_work_order_when_responsibility_history_fails(
        self,
        mocked_history_create,
    ):
        self.client.raise_request_exception = False

        response = self.client.post(
            self.url,
            self.get_valid_post_data(),
        )

        self.assertEqual(response.status_code, 500)

        self.assertFalse(
            WorkOrder.objects.filter(
                title="View Integration Test Work Order",
            ).exists()
        )

        self.assertFalse(
            WorkOrderStatusHistory.objects.filter(
                work_order__title="View Integration Test Work Order",
            ).exists()
        )

        self.assertFalse(
            WorkOrderResponsibilityHistory.objects.filter(
                work_order__title="View Integration Test Work Order",
            ).exists()
        )

        mocked_history_create.assert_called_once()
