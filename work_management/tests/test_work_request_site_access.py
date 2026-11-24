from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from identity.models import UserSiteAccess
from organization.models import Organization, Site
from work_requests.models import WorkRequest


User = get_user_model()


class WorkRequestSiteAccessTests(TestCase):

    def setUp(self):
        self.user_a = User.objects.create_user(
            username="request_user_a",
            password="test123",
        )

        self.user_b = User.objects.create_user(
            username="request_user_b",
            password="test123",
        )

        self.superuser = User.objects.create_superuser(
            username="request_superuser",
            password="test123",
            email="admin@example.com",
        )

        self.organization = Organization.objects.create(
            code="WR-TEST-ORG",
            name="Work Request Test Organization",
        )

        self.site_a = Site.objects.create(
            organization=self.organization,
            code="WR-SITE-A",
            name="Work Request Site A",
        )

        self.site_b = Site.objects.create(
            organization=self.organization,
            code="WR-SITE-B",
            name="Work Request Site B",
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

        self.request_a = self.create_work_request(
            site=self.site_a,
            requested_by=self.user_a,
            title="Request A",
        )

        self.request_b = self.create_work_request(
            site=self.site_b,
            requested_by=self.user_b,
            title="Request B",
        )

    def create_work_request(self, site, requested_by, title):
        return WorkRequest.objects.create(
            site=site,
            requested_by=requested_by,
            title=title,
            description=f"Description for {title}",
            status=WorkRequest.Status.UNDER_REVIEW,
        )

    def test_user_sees_only_requests_from_accessible_site(self):
        self.client.force_login(self.user_a)

        response = self.client.get(
            reverse("work_management:work_request_list")
        )

        self.assertEqual(response.status_code, 200)

        requests = response.context["work_requests"]

        self.assertIn(self.request_a, requests)
        self.assertNotIn(self.request_b, requests)

    def test_user_cannot_open_request_from_another_site(self):
        self.client.force_login(self.user_a)

        response = self.client.get(
            reverse(
                "work_management:work_request_detail",
                kwargs={"pk": self.request_b.pk},
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_user_without_site_access_sees_no_requests(self):
        user = User.objects.create_user(
            username="request_user_no_site",
            password="test123",
        )

        self.client.force_login(user)

        response = self.client.get(
            reverse("work_management:work_request_list")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context["work_requests"].count(),
            0,
        )

    def test_superuser_sees_requests_from_all_active_sites(self):
        self.client.force_login(self.superuser)

        response = self.client.get(
            reverse("work_management:work_request_list")
        )

        self.assertEqual(response.status_code, 200)

        requests = response.context["work_requests"]

        self.assertIn(self.request_a, requests)
        self.assertIn(self.request_b, requests)

    def test_superuser_can_open_request_from_any_active_site(self):
        self.client.force_login(self.superuser)

        response = self.client.get(
            reverse(
                "work_management:work_request_detail",
                kwargs={"pk": self.request_b.pk},
            )
        )

        self.assertEqual(response.status_code, 200)

    def test_inactive_site_access_does_not_grant_visibility(self):
        UserSiteAccess.objects.filter(
            user=self.user_a,
            site=self.site_a,
        ).update(is_active=False)

        self.client.force_login(self.user_a)

        response = self.client.get(
            reverse("work_management:work_request_list")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context["work_requests"].count(),
            0,
        )