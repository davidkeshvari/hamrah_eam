from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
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
    WorkOrderResponsibilityHistory,
)
from work_orders.services import (
    WorkOrderResponsibilityService,
)

User = get_user_model()


class WorkOrderResponsibilityServiceTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="responsibility_test_user",
            password="test-password-123",
            is_active=True,
        )

        self.supervisor = User.objects.create_user(
            username="responsibility_supervisor",
            password="test-password-123",
            is_active=True,
        )

        self.manager = User.objects.create_user(
            username="responsibility_manager",
            password="test-password-123",
            is_active=True,
        )

        self.organization = Organization.objects.create(
            code="RESP-TEST-ORG",
            name="Responsibility Test Organization",
        )

        self.site = Site.objects.create(
            organization=self.organization,
            code="RESP-TEST-SITE",
            name="Responsibility Test Site",
            is_active=True,
        )

        UserSiteAccess.objects.create(
            user=self.user,
            site=self.site,
            is_active=True,
        )

        UserSiteAccess.objects.create(
            user=self.supervisor,
            site=self.site,
            is_active=True,
        )

        UserSiteAccess.objects.create(
            user=self.manager,
            site=self.site,
            is_active=True,
        )

        self.department = Department.objects.create(
            site=self.site,
            code="RESP-MECH",
            name="Responsibility Mechanical",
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

    def create_work_order(self):
        return WorkOrder.objects.create(
            site=self.site,
            title="Responsibility Test Work Order",
            description="Responsibility service test",
            created_by=self.user,
            status=WorkOrder.Status.DRAFT,
        )

    def test_single_supervisor_is_assigned_automatically(self):
        work_order = self.create_work_order()

        result = WorkOrderResponsibilityService.assign_responsibilities(
            work_order=work_order,
            user=self.user,
            execution_department=self.department,
            maintenance_supervisor=None,
            final_approver=self.manager,
            comment="تست تعیین مسئولیت",
        )

        result.refresh_from_db()

        self.assertEqual(
            result.execution_department,
            self.department,
        )
        self.assertEqual(
            result.maintenance_supervisor,
            self.supervisor,
        )
        self.assertEqual(
            result.final_approver,
            self.manager,
        )

    def test_responsibility_history_is_created(self):
        work_order = self.create_work_order()

        WorkOrderResponsibilityService.assign_responsibilities(
            work_order=work_order,
            user=self.user,
            execution_department=self.department,
            maintenance_supervisor=self.supervisor,
            final_approver=self.manager,
            comment="تست تاریخچه مسئولیت",
        )

        history = WorkOrderResponsibilityHistory.objects.get(
            work_order=work_order,
        )

        self.assertIsNone(
            history.previous_execution_department,
        )
        self.assertEqual(
            history.new_execution_department,
            self.department,
        )

        self.assertIsNone(
            history.previous_maintenance_supervisor,
        )
        self.assertEqual(
            history.new_maintenance_supervisor,
            self.supervisor,
        )

        self.assertIsNone(
            history.previous_final_approver,
        )
        self.assertEqual(
            history.new_final_approver,
            self.manager,
        )

        self.assertEqual(
            history.changed_by,
            self.user,
        )

        self.assertEqual(
            history.comment,
            "تست تاریخچه مسئولیت",
        )

    def test_responsibility_assignment_rolls_back_when_history_creation_fails(self):
        work_order = self.create_work_order()

        original_create = WorkOrderResponsibilityHistory.objects.create

        def failing_create(*args, **kwargs):
            raise RuntimeError("history creation failed")

        WorkOrderResponsibilityHistory.objects.create = failing_create

        try:
            with self.assertRaises(RuntimeError):
                WorkOrderResponsibilityService.assign_responsibilities(
                    work_order=work_order,
                    user=self.user,
                    execution_department=self.department,
                    maintenance_supervisor=self.supervisor,
                    final_approver=self.manager,
                    comment="تست rollback مسئولیت",
                )
        finally:
            WorkOrderResponsibilityHistory.objects.create = original_create

        work_order.refresh_from_db()

        self.assertIsNone(work_order.execution_department)
        self.assertIsNone(work_order.maintenance_supervisor)
        self.assertIsNone(work_order.final_approver)

        self.assertFalse(
            WorkOrderResponsibilityHistory.objects.filter(
                work_order=work_order,
            ).exists()
        )    

    def test_assign_responsibilities_updates_existing_work_order(self):
        work_order = self.create_work_order()

        WorkOrderResponsibilityService.assign_responsibilities(
            work_order=work_order,
            user=self.user,
            execution_department=self.department,
            maintenance_supervisor=self.supervisor,
            final_approver=self.manager,
            comment="تست به‌روزرسانی مسئولیت",
        )

        work_order.refresh_from_db()

        self.assertEqual(
            work_order.execution_department_id,
            self.department.id,
        )
        self.assertEqual(
            work_order.maintenance_supervisor_id,
            self.supervisor.id,
        )
        self.assertEqual(
            work_order.final_approver_id,
            self.manager.id,
        )

        history = WorkOrderResponsibilityHistory.objects.get(
            work_order=work_order,
        )

        self.assertIsNone(history.previous_execution_department)
        self.assertEqual(
            history.new_execution_department_id,
            self.department.id,
        )
        self.assertIsNone(history.previous_maintenance_supervisor)
        self.assertEqual(
            history.new_maintenance_supervisor_id,
            self.supervisor.id,
        )
        self.assertIsNone(history.previous_final_approver)
        self.assertEqual(
            history.new_final_approver_id,
            self.manager.id,
        )    

    def test_responsibility_change_creates_history_with_previous_values(self):
        work_order = self.create_work_order()

        WorkOrderResponsibilityService.assign_responsibilities(
            work_order=work_order,
            user=self.user,
            execution_department=self.department,
            maintenance_supervisor=self.supervisor,
            final_approver=self.manager,
            comment="تعیین اولیه مسئولیت",
        )

        second_supervisor = User.objects.create_user(
            username="responsibility_supervisor_2",
            password="test-password-123",
            is_active=True,
        )

        UserSiteAccess.objects.create(
            user=second_supervisor,
            site=self.site,
            is_active=True,
        )

        UserDepartmentAssignment.objects.create(
            user=second_supervisor,
            department=self.department,
            role=UserDepartmentAssignment.Role.SUPERVISOR,
            is_primary=False,
            is_active=True,
            valid_from=timezone.now() - timedelta(days=5),
        )

        WorkOrderResponsibilityService.assign_responsibilities(
            work_order=work_order,
            user=self.user,
            execution_department=self.department,
            maintenance_supervisor=second_supervisor,
            final_approver=self.manager,
            comment="تغییر سرپرست تعمیرات",
        )

        work_order.refresh_from_db()

        self.assertEqual(
            work_order.maintenance_supervisor_id,
            second_supervisor.id,
        )

        histories = WorkOrderResponsibilityHistory.objects.filter(
            work_order=work_order,
        ).order_by("created_at", "id")

        self.assertEqual(histories.count(), 2)

        first_history = histories[0]
        second_history = histories[1]

        self.assertEqual(
            first_history.new_maintenance_supervisor_id,
            self.supervisor.id,
        )

        self.assertEqual(
            second_history.previous_maintenance_supervisor_id,
            self.supervisor.id,
        )

        self.assertEqual(
            second_history.new_maintenance_supervisor_id,
            second_supervisor.id,
        )

        self.assertEqual(
            second_history.comment,
            "تغییر سرپرست تعمیرات",
        )    