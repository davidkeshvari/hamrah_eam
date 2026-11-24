from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from identity.models import (
    UserDepartmentAssignment,
    UserSiteAccess,
)
from organization.models import (
    Department,
    Organization,
    Site,
)
from django.contrib.auth.models import Permission

User = get_user_model()


class WorkOrderRelatedOptionsTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="related_options_user",
            password="test-password-123",
            is_active=True,
        )
        self.add_workorder_permission = Permission.objects.get(
            codename="add_workorder",
        )

        self.user.user_permissions.add(
            self.add_workorder_permission
        )
        self.supervisor_1 = User.objects.create_user(
            username="supervisor_1",
            password="test-password-123",
            is_active=True,
        )

        self.supervisor_2 = User.objects.create_user(
            username="supervisor_2",
            password="test-password-123",
            is_active=True,
        )

        self.manager = User.objects.create_user(
            username="manager_1",
            password="test-password-123",
            is_active=True,
        )

        self.inactive_supervisor = User.objects.create_user(
            username="inactive_supervisor",
            password="test-password-123",
            is_active=False,
        )

        self.organization = Organization.objects.create(
            code="RELATED-OPTIONS-ORG",
            name="Related Options Organization",
        )

        self.site = Site.objects.create(
            organization=self.organization,
            code="RELATED-OPTIONS-SITE",
            name="Related Options Site",
        )

        self.other_site = Site.objects.create(
            organization=self.organization,
            code="RELATED-OPTIONS-OTHER",
            name="Related Options Other Site",
        )

        UserSiteAccess.objects.create(
            user=self.user,
            site=self.site,
            is_active=True,
        )
        UserSiteAccess.objects.create(
            user=self.supervisor_1,
            site=self.site,
            is_active=True,
        )

        UserSiteAccess.objects.create(
            user=self.supervisor_2,
            site=self.site,
            is_active=True,
        )

        UserSiteAccess.objects.create(
            user=self.manager,
            site=self.site,
            is_active=True,
        )

        UserSiteAccess.objects.create(
            user=self.inactive_supervisor,
            site=self.site,
            is_active=True,
        )
        self.department = Department.objects.create(
            site=self.site,
            code="MECH",
            name="Mechanical",
            is_active=True,
        )

        self.other_department = Department.objects.create(
            site=self.other_site,
            code="OTHER",
            name="Other Department",
            is_active=True,
        )

        self.inactive_department = Department.objects.create(
            site=self.site,
            code="INACTIVE",
            name="Inactive Department",
            is_active=False,
        )

        now = timezone.now()

        UserDepartmentAssignment.objects.create(
            user=self.supervisor_1,
            department=self.department,
            role=UserDepartmentAssignment.Role.SUPERVISOR,
            is_primary=True,
            is_active=True,
            valid_from=now - timedelta(days=10),
        )

        UserDepartmentAssignment.objects.create(
            user=self.supervisor_2,
            department=self.department,
            role=UserDepartmentAssignment.Role.SUPERVISOR,
            is_primary=False,
            is_active=True,
            valid_from=now - timedelta(days=5),
        )

        UserDepartmentAssignment.objects.create(
            user=self.manager,
            department=self.department,
            role=UserDepartmentAssignment.Role.MANAGER,
            is_primary=True,
            is_active=True,
            valid_from=now - timedelta(days=10),
        )

        UserDepartmentAssignment.objects.create(
            user=self.inactive_supervisor,
            department=self.department,
            role=UserDepartmentAssignment.Role.SUPERVISOR,
            is_primary=False,
            is_active=True,
            valid_from=now - timedelta(days=10),
        )

        self.url = reverse(
            "work_management:work_order_related_options"
        )

    def test_without_site_returns_empty_response(self):
        self.client.force_login(self.user)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.json(),
            {
                "equipment": [],
                "functional_locations": [],
                "execution_departments": [],
                "maintenance_supervisors": [],
                "final_approvers": [],
            },
        )

    def test_accessible_site_returns_departments_and_final_approvers(self):
        self.client.force_login(self.user)

        response = self.client.get(
            self.url,
            {"site": str(self.site.pk)},
        )

        self.assertEqual(response.status_code, 200)

        data = response.json()

        department_ids = {
            item["id"]
            for item in data["execution_departments"]
        }

        self.assertIn(
            str(self.department.pk),
            department_ids,
        )

        final_approver_ids = {
            item["id"]
            for item in data["final_approvers"]
        }

        self.assertIn(
            str(self.manager.pk),
            final_approver_ids,
        )

    def test_department_returns_only_eligible_supervisors(self):
        self.client.force_login(self.user)

        response = self.client.get(
            self.url,
            {
                "site": str(self.site.pk),
                "department": str(self.department.pk),
            },
        )

        self.assertEqual(response.status_code, 200)

        data = response.json()

        supervisor_ids = {
            item["id"]
            for item in data["maintenance_supervisors"]
        }

        self.assertEqual(
            supervisor_ids,
            {
                str(self.supervisor_1.pk),
                str(self.supervisor_2.pk),
            },
        )

    def test_department_from_another_site_returns_no_supervisors(self):
        self.client.force_login(self.user)

        response = self.client.get(
            self.url,
            {
                "site": str(self.site.pk),
                "department": str(self.other_department.pk),
            },
        )

        self.assertEqual(response.status_code, 200)

        data = response.json()

        self.assertEqual(
            data["maintenance_supervisors"],
            [],
        )

    def test_inactive_department_returns_no_supervisors(self):
        self.client.force_login(self.user)

        response = self.client.get(
            self.url,
            {
                "site": str(self.site.pk),
                "department": str(self.inactive_department.pk),
            },
        )

        self.assertEqual(response.status_code, 200)

        data = response.json()

        self.assertEqual(
            data["maintenance_supervisors"],
            [],
        )

    def test_inactive_user_is_not_returned_as_supervisor(self):
        self.client.force_login(self.user)

        response = self.client.get(
            self.url,
            {
                "site": str(self.site.pk),
                "department": str(self.department.pk),
            },
        )

        self.assertEqual(response.status_code, 200)

        data = response.json()

        supervisor_ids = {
            item["id"]
            for item in data["maintenance_supervisors"]
        }

        self.assertNotIn(
            str(self.inactive_supervisor.pk),
            supervisor_ids,
        )

    def test_user_without_site_access_gets_empty_response(self):
        user_without_access = User.objects.create_user(
            username="no_site_access_related_options",
            password="test-password-123",
            is_active=True,
        )
        user_without_access.user_permissions.add(
            self.add_workorder_permission
        )
        self.client.force_login(user_without_access)

        response = self.client.get(
            self.url,
            {"site": str(self.site.pk)},
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.json(),
            {
                "equipment": [],
                "functional_locations": [],
                "execution_departments": [],
                "maintenance_supervisors": [],
                "final_approvers": [],
            },
        )


    def test_expired_supervisor_assignment_is_not_returned(self):
        expired_supervisor = User.objects.create_user(
            username="expired_supervisor",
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

        self.client.force_login(self.user)

        response = self.client.get(
            self.url,
            {
                "site": str(self.site.pk),
                "department": str(self.department.pk),
            },
        )

        self.assertEqual(response.status_code, 200)

        supervisor_ids = {
            item["id"]
            for item in response.json()["maintenance_supervisors"]
        }

        self.assertNotIn(
            str(expired_supervisor.pk),
            supervisor_ids,
        )    


    def test_future_supervisor_assignment_is_not_returned(self):
        future_supervisor = User.objects.create_user(
            username="future_supervisor",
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

        self.client.force_login(self.user)

        response = self.client.get(
            self.url,
            {
                "site": str(self.site.pk),
                "department": str(self.department.pk),
            },
        )

        self.assertEqual(response.status_code, 200)

        supervisor_ids = {
            item["id"]
            for item in response.json()["maintenance_supervisors"]
        }

        self.assertNotIn(
            str(future_supervisor.pk),
            supervisor_ids,
        )    