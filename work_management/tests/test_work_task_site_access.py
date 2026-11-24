
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from identity.models import UserSiteAccess
from maintenance.models import WorkOrderTask
from organization.models import Organization, Site
from work_orders.models import WorkOrder


User = get_user_model()


class WorkTaskSiteAccessTests(TestCase):

    def setUp(self):
        self.user_a = User.objects.create_user(
            username="task_site_a_user",
            password="test-password-123",
        )

        self.user_b = User.objects.create_user(
            username="task_site_b_user",
            password="test-password-123",
        )

        self.superuser = User.objects.create_superuser(
            username="task_site_admin",
            password="test-password-123",
        )

        self.organization = Organization.objects.create(
            code="TASK-ACCESS-ORG",
            name="Task Access Test Organization",
        )

        self.site_a = Site.objects.create(
            organization=self.organization,
            code="TASK-SITE-A",
            name="Task Site A",
        )

        self.site_b = Site.objects.create(
            organization=self.organization,
            code="TASK-SITE-B",
            name="Task Site B",
        )

        UserSiteAccess.objects.create(
            user=self.user_a,
            site=self.site_a,
            is_active=True,
        )

        UserSiteAccess.objects.create(
            user=self.user_b,
            site=self.site_b,
            is_active=True,
        )

        self.work_order_a = WorkOrder.objects.create(
            site=self.site_a,
            title="Work Order A",
            created_by=self.user_a,
            status=WorkOrder.Status.DRAFT,
        )

        self.work_order_b = WorkOrder.objects.create(
            site=self.site_b,
            title="Work Order B",
            created_by=self.user_b,
            status=WorkOrder.Status.DRAFT,
        )

        self.task_a = WorkOrderTask.objects.create(
            work_order=self.work_order_a,
            sequence=1,
            title="Task belonging to Site A",
            status=WorkOrderTask.Status.NOT_STARTED,
        )

        self.task_b = WorkOrderTask.objects.create(
            work_order=self.work_order_b,
            sequence=1,
            title="Task belonging to Site B",
            status=WorkOrderTask.Status.NOT_STARTED,
        )

        self.list_url = reverse(
            "work_management:work_task_list"
        )

    def test_user_sees_only_tasks_of_accessible_site(self):
        self.client.force_login(self.user_a)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.task_a.title)
        self.assertNotContains(response, self.task_b.title)

    def test_user_without_site_access_sees_no_tasks(self):
        user = User.objects.create_user(
            username="task_no_site_user",
            password="test-password-123",
        )

        self.client.force_login(user)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, self.task_a.title)
        self.assertNotContains(response, self.task_b.title)
        self.assertEqual(response.context["tasks"].count(), 0)

    def test_superuser_sees_tasks_of_all_active_sites(self):
        self.client.force_login(self.superuser)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.task_a.title)
        self.assertContains(response, self.task_b.title)

    def test_inactive_site_access_does_not_grant_task_visibility(self):
        UserSiteAccess.objects.filter(
            user=self.user_a,
            site=self.site_a,
        ).update(is_active=False)

        self.client.force_login(self.user_a)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, self.task_a.title)
        self.assertEqual(response.context["tasks"].count(), 0)
