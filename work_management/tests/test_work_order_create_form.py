from datetime import timedelta

from django.contrib.auth import get_user_model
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
from work_management.forms import WorkOrderCreateForm
from work_orders.models import WorkOrder

User = get_user_model()


class WorkOrderCreateFormTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="form_test_user",
            password="test-password-123",
            is_active=True,
        )

        self.supervisor = User.objects.create_user(
            username="form_supervisor",
            password="test-password-123",
            is_active=True,
        )

        self.manager = User.objects.create_user(
            username="form_manager",
            password="test-password-123",
            is_active=True,
        )

        self.organization = Organization.objects.create(
            code="FORM-TEST-ORG",
            name="Form Test Organization",
        )

        self.site = Site.objects.create(
            organization=self.organization,
            code="FORM-TEST-SITE",
            name="Form Test Site",
        )

        self.other_site = Site.objects.create(
            organization=self.organization,
            code="FORM-OTHER-SITE",
            name="Other Form Test Site",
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

        self.department = Department.objects.create(
            site=self.site,
            code="FORM-MECH",
            name="Form Mechanical",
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

    def test_form_initializes_for_authenticated_user(self):
        form = WorkOrderCreateForm(
            user=self.user,
        )

        self.assertIn(
            self.site,
            form.fields["site"].queryset,
        )

        self.assertNotIn(
            self.other_site,
            form.fields["site"].queryset,
        )

    def test_execution_department_is_required(self):
        form = WorkOrderCreateForm(
            user=self.user,
        )

        self.assertTrue(
            form.fields["execution_department"].required
        )

    def test_final_approver_is_optional(self):
        form = WorkOrderCreateForm(
            user=self.user,
        )

        self.assertFalse(
            form.fields["final_approver"].required
        )

    def test_eligible_supervisor_is_available(self):
        form = WorkOrderCreateForm(
            data={
                "site": str(self.site.pk),
                "execution_department": str(self.department.pk),
            },
            user=self.user,
        )

        supervisor_queryset = form.fields[
            "maintenance_supervisor"
        ].queryset

        self.assertIn(
            self.supervisor,
            supervisor_queryset,
        )    

    def test_single_supervisor_is_selected_automatically(self):
        form = WorkOrderCreateForm(
            data={
                "site": str(self.site.pk),
                "execution_department": str(self.department.pk),
            },
            user=self.user,
        )

        self.assertEqual(
            form.fields["maintenance_supervisor"].initial,
            self.supervisor.pk,
        )    

    def test_expired_supervisor_is_not_available(self):
        expired_supervisor = User.objects.create_user(
            username="expired_form_supervisor",
            password="test-password-123",
            is_active=True,
        )

        UserSiteAccess.objects.create(
            user=expired_supervisor,
            site=self.site,
            is_active=True,
        )

        now = timezone.now()

        UserDepartmentAssignment.objects.create(
            user=expired_supervisor,
            department=self.department,
            role=UserDepartmentAssignment.Role.SUPERVISOR,
            is_primary=False,
            is_active=True,
            valid_from=now - timedelta(days=10),
            valid_until=now - timedelta(days=1),
        )

        form = WorkOrderCreateForm(
            data={
                "site": str(self.site.pk),
                "execution_department": str(self.department.pk),
            },
            user=self.user,
        )

        self.assertNotIn(
            expired_supervisor,
            form.fields["maintenance_supervisor"].queryset,
        )    

    def test_future_supervisor_is_not_available(self):
        future_supervisor = User.objects.create_user(
            username="future_form_supervisor",
            password="test-password-123",
            is_active=True,
        )

        UserSiteAccess.objects.create(
            user=future_supervisor,
            site=self.site,
            is_active=True,
        )

        now = timezone.now()

        UserDepartmentAssignment.objects.create(
            user=future_supervisor,
            department=self.department,
            role=UserDepartmentAssignment.Role.SUPERVISOR,
            is_primary=False,
            is_active=True,
            valid_from=now + timedelta(days=1),
            valid_until=now + timedelta(days=10),
        )

        form = WorkOrderCreateForm(
            data={
                "site": str(self.site.pk),
                "execution_department": str(self.department.pk),
            },
            user=self.user,
        )

        self.assertNotIn(
            future_supervisor,
            form.fields["maintenance_supervisor"].queryset,
        )    

    
    def test_single_supervisor_is_auto_selected_on_post(self):
        data = {
            "site": str(self.site.pk),
            "equipment": "",
            "functional_location": "",
            "title": "Test Work Order",
            "description": "Test description",
            "work_type": WorkOrder.WorkType.CORRECTIVE,
            "priority": WorkOrder.Priority.NORMAL,
            "planned_start": "",
            "planned_end": "",
            "execution_department": str(self.department.pk),
            "maintenance_supervisor": "",
            "final_approver": "",
        }

        form = WorkOrderCreateForm(
            data=data,
            user=self.user,
        )

        self.assertTrue(
            form.is_valid(),
            msg=f"Form errors: {form.errors}",
        )

        self.assertEqual(
            form.cleaned_data["maintenance_supervisor"],
            self.supervisor,
        )
    

    def test_multiple_supervisors_require_manual_selection(self):
        second_supervisor = User.objects.create_user(
            username="form_supervisor_2",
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

        data = {
            "site": str(self.site.pk),
            "equipment": "",
            "functional_location": "",
            "title": "Multiple Supervisor Test",
            "description": "",
            "work_type": WorkOrder.WorkType.CORRECTIVE,
            "priority": WorkOrder.Priority.NORMAL,
            "planned_start": "",
            "planned_end": "",
            "execution_department": str(self.department.pk),
            "maintenance_supervisor": "",
            "final_approver": "",
        }

        form = WorkOrderCreateForm(data=data, user=self.user)

        self.assertFalse(form.is_valid())
        self.assertIn("maintenance_supervisor", form.errors)
        self.assertIn(
            "چند سرپرست",
            str(form.errors["maintenance_supervisor"]),
        )



    def test_supervisor_from_another_department_is_rejected(self):
        other_department = Department.objects.create(
            site=self.site,
            code="FORM-ELEC",
            name="Form Electrical",
            is_active=True,
        )

        other_supervisor = User.objects.create_user(
            username="other_department_supervisor",
            password="test-password-123",
            is_active=True,
        )

        UserSiteAccess.objects.create(
            user=other_supervisor,
            site=self.site,
            is_active=True,
        )

        UserDepartmentAssignment.objects.create(
            user=other_supervisor,
            department=other_department,
            role=UserDepartmentAssignment.Role.SUPERVISOR,
            is_primary=True,
            is_active=True,
            valid_from=timezone.now() - timedelta(days=5),
        )

        data = {
            "site": str(self.site.pk),
            "equipment": "",
            "functional_location": "",
            "title": "Wrong Department Supervisor Test",
            "description": "",
            "work_type": WorkOrder.WorkType.CORRECTIVE,
            "priority": WorkOrder.Priority.NORMAL,
            "planned_start": "",
            "planned_end": "",
            "execution_department": str(self.department.pk),
            "maintenance_supervisor": str(other_supervisor.pk),
            "final_approver": "",
        }

        form = WorkOrderCreateForm(data=data, user=self.user)

        self.assertFalse(form.is_valid())
        self.assertIn("maintenance_supervisor", form.errors)
