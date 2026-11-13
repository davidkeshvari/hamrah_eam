
from django.test import TestCase
from django.urls import reverse
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission

from rest_framework.test import APIClient

from organization.models import Organization, Site
from identity.models import UserSiteAccess
from assets.models import FunctionalLocation


User = get_user_model()


class FunctionalLocationValidationAPITest(TestCase):

    @classmethod
    def setUpTestData(cls):

        cls.organization = Organization.objects.create(
            code="TEST-FL-ORG",
            name="Functional Location Test Organization",
        )

        cls.site_a = Site.objects.create(
            organization=cls.organization,
            code="TEST-FL-A",
            name="Functional Location Site A",
        )

        cls.site_b = Site.objects.create(
            organization=cls.organization,
            code="TEST-FL-B",
            name="Functional Location Site B",
        )

        cls.location_a = FunctionalLocation.objects.create(
            site=cls.site_a,
            code="TEST-FL-001",
            name="Functional Location A",
        )

        cls.location_b = FunctionalLocation.objects.create(
            site=cls.site_b,
            code="TEST-FL-002",
            name="Functional Location B",
        )

        cls.group = Group.objects.create(
            name="Functional Location Validation Manager",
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

        cls.user = User.objects.create_user(
            username="fl_validation_manager",
            password="TestPassword123!",
        )

        cls.user.groups.add(cls.group)

        UserSiteAccess.objects.create(
            user=cls.user,
            site=cls.site_a,
            is_active=True,
        )

        UserSiteAccess.objects.create(
            user=cls.user,
            site=cls.site_b,
            is_active=True,
        )

        cls.url = reverse("functional-location-list")

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def valid_location_data(self, **overrides):

        data = {
            "site": str(self.site_a.pk),
            "code": "TEST-FL-NEW",
            "name": "New Functional Location",
        }

        data.update(overrides)

        return data

    def test_duplicate_code_in_same_site_is_rejected(self):

        data = self.valid_location_data(
            code=self.location_a.code,
        )

        response = self.client.post(
            self.url,
            data,
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_same_code_in_different_sites_is_allowed(self):

        data = self.valid_location_data(
            site=str(self.site_b.pk),
            code=self.location_a.code,
        )

        response = self.client.post(
            self.url,
            data,
            format="json",
        )

        self.assertEqual(response.status_code, 201)

    def test_parent_from_another_site_is_rejected(self):

        data = self.valid_location_data(
            parent=str(self.location_b.pk),
        )

        response = self.client.post(
            self.url,
            data,
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_valid_parent_in_same_site_is_accepted(self):

        data = self.valid_location_data(
            parent=str(self.location_a.pk),
        )

        response = self.client.post(
            self.url,
            data,
            format="json",
        )

        self.assertEqual(response.status_code, 201)

    def test_missing_code_is_rejected(self):

        data = self.valid_location_data()
        data.pop("code")

        response = self.client.post(
            self.url,
            data,
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_missing_name_is_rejected(self):

        data = self.valid_location_data()
        data.pop("name")

        response = self.client.post(
            self.url,
            data,
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_parent_cannot_be_itself(self):

        url = reverse(
            "functional-location-detail",
            kwargs={"pk": self.location_a.pk},
        )

        response = self.client.patch(
            url,
            {"parent": str(self.location_a.pk)},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_circular_hierarchy_is_rejected(self):

        child = FunctionalLocation.objects.create(
            site=self.site_a,
            parent=self.location_a,
            code="TEST-FL-CHILD",
            name="Child Functional Location",
        )

        url = reverse(
            "functional-location-detail",
            kwargs={"pk": self.location_a.pk},
        )

        response = self.client.patch(
            url,
            {"parent": str(child.pk)},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
