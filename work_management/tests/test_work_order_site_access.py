
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from identity.models import UserSiteAccess
from organization.models import Organization, Site
from work_orders.models import WorkOrder


User = get_user_model()


class WorkOrderSiteAccessTests(TestCase):

    def setUp(self):
        # کاربران
        self.user_a = User.objects.create_user(
            username="site_a_user",
            password="test-password-123",
        )

        self.user_b = User.objects.create_user(
            username="site_b_user",
            password="test-password-123",
        )

        self.superuser = User.objects.create_superuser(
            username="site_admin",
            password="test-password-123",
        )

        # سازمان
        self.organization = Organization.objects.create(
            code="ACCESS-TEST-ORG",
            name="Access Test Organization",
        )

        # سایت‌ها
        self.site_a = Site.objects.create(
            organization=self.organization,
            code="ACCESS-SITE-A",
            name="Access Test Site A",
        )

        self.site_b = Site.objects.create(
            organization=self.organization,
            code="ACCESS-SITE-B",
            name="Access Test Site B",
        )

        # دسترسی کاربران به سایت‌ها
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

        # دستورکارهای آزمایشی
        self.work_order_a = WorkOrder.objects.create(
            site=self.site_a,
            title="Work Order Site A",
            description="Test work order for site A",
            created_by=self.user_a,
            status=WorkOrder.Status.DRAFT,
        )

        self.work_order_b = WorkOrder.objects.create(
            site=self.site_b,
            title="Work Order Site B",
            description="Test work order for site B",
            created_by=self.user_b,
            status=WorkOrder.Status.DRAFT,
        )

        self.list_url = reverse(
            "work_management:work_order_list"
        )

    def test_user_sees_only_work_orders_of_accessible_site(self):
        """
        کاربر سایت A فقط دستورکارهای سایت A را مشاهده می‌کند.
        """
        self.client.force_login(self.user_a)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 200)

        self.assertContains(
            response,
            self.work_order_a.work_order_number,
        )

        self.assertNotContains(
            response,
            self.work_order_b.work_order_number,
        )

    def test_user_cannot_open_work_order_of_unauthorized_site(self):
        """
        کاربر سایت A نمی‌تواند جزئیات دستورکار سایت B را مشاهده کند.
        """
        self.client.force_login(self.user_a)

        detail_url = reverse(
            "work_management:work_order_detail",
            kwargs={"pk": self.work_order_b.pk},
        )

        response = self.client.get(detail_url)

        self.assertEqual(response.status_code, 404)

    def test_user_without_site_access_sees_empty_work_order_list(self):
        """
        کاربری که هیچ سایت مجازی ندارد، فهرست خالی مشاهده می‌کند.
        """
        user_without_access = User.objects.create_user(
            username="no_site_access_user",
            password="test-password-123",
        )

        self.client.force_login(user_without_access)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 200)

        self.assertNotContains(
            response,
            self.work_order_a.work_order_number,
        )

        self.assertNotContains(
            response,
            self.work_order_b.work_order_number,
        )

        self.assertEqual(
            response.context["work_orders"].count(),
            0,
        )

    def test_superuser_can_see_work_orders_of_all_active_sites(self):
        """
        Superuser دستورکارهای تمام سایت‌های فعال را مشاهده می‌کند.
        """
        self.client.force_login(self.superuser)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 200)

        self.assertContains(
            response,
            self.work_order_a.work_order_number,
        )

        self.assertContains(
            response,
            self.work_order_b.work_order_number,
        )

    def test_user_cannot_open_work_order_without_site_access(self):
        """
        کاربر بدون دسترسی به سایت نمی‌تواند جزئیات دستورکار را باز کند.
        """
        user_without_access = User.objects.create_user(
            username="unauthorized_detail_user",
            password="test-password-123",
        )

        self.client.force_login(user_without_access)

        detail_url = reverse(
            "work_management:work_order_detail",
            kwargs={"pk": self.work_order_a.pk},
        )

        response = self.client.get(detail_url)

        self.assertEqual(response.status_code, 404)

    def test_inactive_site_access_does_not_grant_visibility(self):
        """
        غیرفعال کردن دسترسی سایت، مشاهده دستورکارهای آن را مسدود می‌کند.
        """
        UserSiteAccess.objects.filter(
            user=self.user_a,
            site=self.site_a,
        ).update(is_active=False)

        self.client.force_login(self.user_a)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 200)

        self.assertNotContains(
            response,
            self.work_order_a.work_order_number,
        )

        self.assertEqual(
            response.context["work_orders"].count(),
            0,
        )
