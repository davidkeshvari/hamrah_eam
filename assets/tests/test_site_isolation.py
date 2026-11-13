from django.test import TestCase
from django.urls import reverse
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission

from rest_framework.test import APIClient

from organization.models import Organization, Site
from identity.models import UserSiteAccess
from assets.models import (
    FunctionalLocation,
    EquipmentClass,
    EquipmentType,
    Equipment,
)


User = get_user_model()


class EquipmentSiteIsolationTest(TestCase):

    @classmethod
    def setUpTestData(cls):

        # Organization
        cls.organization = Organization.objects.create(
            code="TEST-ISO-ORG",
            name="Site Isolation Test Organization",
        )

        # Two sites
        cls.site_a = Site.objects.create(
            organization=cls.organization,
            code="TEST-ISO-A",
            name="Test Site A",
        )

        cls.site_b = Site.objects.create(
            organization=cls.organization,
            code="TEST-ISO-B",
            name="Test Site B",
        )

        # Functional Locations
        cls.location_a = FunctionalLocation.objects.create(
            site=cls.site_a,
            code="TEST-ISO-FL-A",
            name="Test Location A",
        )

        cls.location_b = FunctionalLocation.objects.create(
            site=cls.site_b,
            code="TEST-ISO-FL-B",
            name="Test Location B",
        )

        # Equipment Class and Type
        cls.equipment_class = EquipmentClass.objects.create(
            code="TEST-ISO-CLASS",
            name="Test Equipment Class",
        )

        cls.equipment_type = EquipmentType.objects.create(
            equipment_class=cls.equipment_class,
            code="TEST-ISO-TYPE",
            name="Test Equipment Type",
        )

        # Equipment in Site A
        cls.equipment_a = Equipment.objects.create(
            site=cls.site_a,
            functional_location=cls.location_a,
            equipment_type=cls.equipment_type,
            tag_number="TEST-ISO-EQ-A",
            name="Equipment A",
        )

        # Equipment in Site B
        cls.equipment_b = Equipment.objects.create(
            site=cls.site_b,
            functional_location=cls.location_b,
            equipment_type=cls.equipment_type,
            tag_number="TEST-ISO-EQ-B",
            name="Equipment B",
        )

        # Maintenance Manager permissions
        cls.group = Group.objects.create(
            name="Maintenance Manager"
        )

        permissions = Permission.objects.filter(
            content_type__app_label="assets",
            codename__in=[
                "view_equipment",
                "add_equipment",
                "change_equipment",
            ],
        )

        cls.group.permissions.set(permissions)

        # Manager with access only to Site A
        cls.manager = User.objects.create_user(
            username="iso_manager",
            password="TestPassword123!",
        )
        cls.manager.groups.add(cls.group)

        UserSiteAccess.objects.create(
            user=cls.manager,
            site=cls.site_a,
            is_active=True,
        )

        # Manager without site access
        cls.no_access_user = User.objects.create_user(
            username="iso_no_access",
            password="TestPassword123!",
        )
        cls.no_access_user.groups.add(cls.group)

        # Manager with inactive access to Site A
        cls.inactive_user = User.objects.create_user(
            username="iso_inactive",
            password="TestPassword123!",
        )
        cls.inactive_user.groups.add(cls.group)

        UserSiteAccess.objects.create(
            user=cls.inactive_user,
            site=cls.site_a,
            is_active=False,
        )

        # Superuser
        cls.superuser = User.objects.create_user(
            username="iso_superuser",
            password="TestPassword123!",
        )
        cls.superuser.is_staff = True
        cls.superuser.is_superuser = True
        cls.superuser.save()

        cls.url = reverse("equipment-list")

    def setUp(self):
        self.client = APIClient()

    def authenticate(self, user):
        self.client.force_authenticate(user=user)

    def get_list_results(self, response):
        if isinstance(response.data, dict) and "results" in response.data:
            return response.data["results"]
        return response.data

    def test_manager_sees_only_authorized_site_equipment(self):
        self.authenticate(self.manager)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

        results = self.get_list_results(response)

        self.assertEqual(len(results), 1)
        self.assertEqual(
            str(results[0]["id"]),
            str(self.equipment_a.pk),
        )

    def test_manager_cannot_retrieve_other_site_equipment(self):
        self.authenticate(self.manager)

        url = reverse(
            "equipment-detail",
            kwargs={"pk": self.equipment_b.pk},
        )

        response = self.client.get(url)

        self.assertEqual(response.status_code, 404)

    def test_manager_can_create_equipment_in_authorized_site(self):
        self.authenticate(self.manager)

        data = {
            "site": str(self.site_a.pk),
            "functional_location": str(self.location_a.pk),
            "equipment_type": str(self.equipment_type.pk),
            "tag_number": "TEST-ISO-NEW-A",
            "name": "New Equipment A",
        }

        response = self.client.post(self.url, data, format="json")

        self.assertEqual(response.status_code, 201)

    def test_manager_cannot_create_equipment_in_unauthorized_site(self):
        self.authenticate(self.manager)

        data = {
            "site": str(self.site_b.pk),
            "functional_location": str(self.location_b.pk),
            "equipment_type": str(self.equipment_type.pk),
            "tag_number": "TEST-ISO-NEW-B",
            "name": "New Equipment B",
        }

        response = self.client.post(self.url, data, format="json")

        self.assertEqual(response.status_code, 403)

    def test_manager_can_update_equipment_in_authorized_site(self):
        self.authenticate(self.manager)

        url = reverse(
            "equipment-detail",
            kwargs={"pk": self.equipment_a.pk},
        )

        response = self.client.patch(
            url,
            {"name": "Updated Equipment A"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)

    def test_manager_cannot_transfer_equipment_to_unauthorized_site(self):
        self.authenticate(self.manager)

        url = reverse(
            "equipment-detail",
            kwargs={"pk": self.equipment_a.pk},
        )

        data = {
            "site": str(self.site_b.pk),
            "functional_location": str(self.location_b.pk),
        }

        response = self.client.patch(
            url,
            data,
            format="json",
        )

        self.assertEqual(response.status_code, 403)

    def test_user_without_site_access_sees_no_equipment(self):
        self.authenticate(self.no_access_user)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

        results = self.get_list_results(response)

        self.assertEqual(len(results), 0)

    def test_user_with_inactive_site_access_sees_no_equipment(self):
        self.authenticate(self.inactive_user)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

        results = self.get_list_results(response)

        self.assertEqual(len(results), 0)

    def test_superuser_can_see_equipment_from_all_sites(self):
        self.authenticate(self.superuser)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

        results = self.get_list_results(response)

        self.assertEqual(len(results), 2)