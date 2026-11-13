
from django.test import TestCase
from django.urls import reverse
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission

from rest_framework.test import APIClient

from organization.models import Organization, Site
from identity.models import UserSiteAccess
from assets.models import FunctionalLocation


User = get_user_model()


class FunctionalLocationSiteIsolationTest(TestCase):

    @classmethod
    def setUpTestData(cls):

        cls.organization = Organization.objects.create(
            code="TEST-FLISO-ORG",
            name="Functional Location Isolation Organization",
        )

        cls.site_a = Site.objects.create(
            organization=cls.organization,
            code="TEST-FLISO-A",
            name="Functional Location Site A",
        )

        cls.site_b = Site.objects.create(
            organization=cls.organization,
            code="TEST-FLISO-B",
            name="Functional Location Site B",
        )

        cls.location_a = FunctionalLocation.objects.create(
            site=cls.site_a,
            code="TEST-FLISO-A-001",
            name="Functional Location A",
        )

        cls.location_b = FunctionalLocation.objects.create(
            site=cls.site_b,
            code="TEST-FLISO-B-001",
            name="Functional Location B",
        )

        cls.group = Group.objects.create(
            name="FL Isolation Manager",
        )

        permissions = Permission.objects.filter(
            content_type__app_label="assets",
            codename__in=[
                "view_functionallocation",
                "add_functionallocation",
                "change_functionallocation",
            ],
        )

        cls.group.permissions.set(permissions)

        cls.manager = User.objects.create_user(
            username="fl_iso_manager",
            password="TestPassword123!",
        )

        cls.manager.groups.add(cls.group)

        UserSiteAccess.objects.create(
            user=cls.manager,
            site=cls.site_a,
            is_active=True,
        )

        cls.no_access_user = User.objects.create_user(
            username="fl_iso_no_access",
            password="TestPassword123!",
        )

        cls.no_access_user.groups.add(cls.group)

        cls.inactive_user = User.objects.create_user(
            username="fl_iso_inactive",
            password="TestPassword123!",
        )

        cls.inactive_user.groups.add(cls.group)

        UserSiteAccess.objects.create(
            user=cls.inactive_user,
            site=cls.site_a,
            is_active=False,
        )

        cls.superuser = User.objects.create_user(
            username="fl_iso_superuser",
            password="TestPassword123!",
        )

        cls.superuser.is_staff = True
        cls.superuser.is_superuser = True
        cls.superuser.save()

        cls.url = reverse("functional-location-list")

    def setUp(self):
        self.client = APIClient()

    def authenticate(self, user):
        self.client.force_authenticate(user=user)

    def get_list_results(self, response):
        if isinstance(response.data, dict) and "results" in response.data:
            return response.data["results"]
        return response.data

    def test_manager_sees_only_authorized_site_locations(self):

        self.authenticate(self.manager)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

        results = self.get_list_results(response)

        self.assertEqual(len(results), 1)

        self.assertEqual(
            str(results[0]["id"]),
            str(self.location_a.pk),
        )

    def test_manager_cannot_retrieve_other_site_location(self):

        self.authenticate(self.manager)

        url = reverse(
            "functional-location-detail",
            kwargs={"pk": self.location_b.pk},
        )

        response = self.client.get(url)

        self.assertEqual(response.status_code, 404)

    def test_manager_can_create_location_in_authorized_site(self):

        self.authenticate(self.manager)

        data = {
            "site": str(self.site_a.pk),
            "code": "FLISO-NEW-A",
            "name": "New Functional Location A",
        }

        response = self.client.post(
            self.url,
            data,
            format="json",
        )

        self.assertEqual(response.status_code, 201)

    def test_manager_cannot_create_location_in_unauthorized_site(self):

        self.authenticate(self.manager)

        data = {
            "site": str(self.site_b.pk),
            "code": "FLISO-NEW-B",
            "name": "New Functional Location B",
        }

        response = self.client.post(
            self.url,
            data,
            format="json",
        )

        self.assertEqual(response.status_code, 403)

    def test_manager_can_update_location_in_authorized_site(self):

        self.authenticate(self.manager)

        url = reverse(
            "functional-location-detail",
            kwargs={"pk": self.location_a.pk},
        )

        response = self.client.patch(
            url,
            {"name": "Updated Functional Location A"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)

    def test_manager_cannot_transfer_location_to_unauthorized_site(self):

        self.authenticate(self.manager)

        url = reverse(
            "functional-location-detail",
            kwargs={"pk": self.location_a.pk},
        )

        response = self.client.patch(
            url,
            {"site": str(self.site_b.pk)},
            format="json",
        )

        self.assertEqual(response.status_code, 403)

    def test_user_without_site_access_sees_no_locations(self):

        self.authenticate(self.no_access_user)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

        results = self.get_list_results(response)

        self.assertEqual(len(results), 0)

    def test_user_with_inactive_site_access_sees_no_locations(self):

        self.authenticate(self.inactive_user)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

        results = self.get_list_results(response)

        self.assertEqual(len(results), 0)

    def test_superuser_can_see_locations_from_all_sites(self):

        self.authenticate(self.superuser)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

        results = self.get_list_results(response)

        self.assertEqual(len(results), 2)
