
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


class EquipmentValidationAPITest(TestCase):

    @classmethod
    def setUpTestData(cls):

        cls.organization = Organization.objects.create(
            code="TEST-VAL-ORG",
            name="Validation Test Organization",
        )

        cls.site_a = Site.objects.create(
            organization=cls.organization,
            code="TEST-VAL-A",
            name="Validation Site A",
        )

        cls.site_b = Site.objects.create(
            organization=cls.organization,
            code="TEST-VAL-B",
            name="Validation Site B",
        )

        cls.location_a = FunctionalLocation.objects.create(
            site=cls.site_a,
            code="TEST-VAL-FL-A",
            name="Validation Location A",
        )

        cls.location_b = FunctionalLocation.objects.create(
            site=cls.site_b,
            code="TEST-VAL-FL-B",
            name="Validation Location B",
        )

        cls.equipment_class = EquipmentClass.objects.create(
            code="TEST-VAL-CLASS",
            name="Validation Equipment Class",
        )

        cls.equipment_type = EquipmentType.objects.create(
            equipment_class=cls.equipment_class,
            code="TEST-VAL-TYPE",
            name="Validation Equipment Type",
        )

        cls.group = Group.objects.create(
            name="Validation Manager",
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

        cls.user = User.objects.create_user(
            username="validation_manager",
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

        cls.equipment = Equipment.objects.create(
            site=cls.site_a,
            functional_location=cls.location_a,
            equipment_type=cls.equipment_type,
            tag_number="TEST-VAL-001",
            name="Validation Test Equipment",
        )

        cls.url = reverse("equipment-list")

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def valid_equipment_data(self, **overrides):

        data = {
            "site": str(self.site_a.pk),
            "functional_location": str(self.location_a.pk),
            "equipment_type": str(self.equipment_type.pk),
            "tag_number": "TEST-VAL-NEW",
            "name": "New Validation Equipment",
        }

        data.update(overrides)

        return data

    def test_duplicate_tag_number_in_same_site_is_rejected(self):

        data = self.valid_equipment_data(
            tag_number=self.equipment.tag_number,
        )

        response = self.client.post(
            self.url,
            data,
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_same_tag_number_in_different_sites_is_allowed(self):

        data = self.valid_equipment_data(
            site=str(self.site_b.pk),
            functional_location=str(self.location_b.pk),
            tag_number=self.equipment.tag_number,
        )

        response = self.client.post(
            self.url,
            data,
            format="json",
        )

        self.assertEqual(response.status_code, 201)

    def test_functional_location_from_another_site_is_rejected(self):

        data = self.valid_equipment_data(
            functional_location=str(self.location_b.pk),
        )

        response = self.client.post(
            self.url,
            data,
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_criticality_below_one_is_rejected(self):

        data = self.valid_equipment_data(
            criticality=0,
        )

        response = self.client.post(
            self.url,
            data,
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_criticality_above_five_is_rejected(self):

        data = self.valid_equipment_data(
            criticality=6,
        )

        response = self.client.post(
            self.url,
            data,
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_valid_criticality_is_accepted(self):

        data = self.valid_equipment_data(
            criticality=3,
        )

        response = self.client.post(
            self.url,
            data,
            format="json",
        )

        self.assertEqual(response.status_code, 201)

    def test_invalid_status_is_rejected(self):

        data = self.valid_equipment_data(
            status="INVALID_STATUS",
        )

        response = self.client.post(
            self.url,
            data,
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_missing_tag_number_is_rejected(self):

        data = self.valid_equipment_data()
        data.pop("tag_number")

        response = self.client.post(
            self.url,
            data,
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_missing_name_is_rejected(self):

        data = self.valid_equipment_data()
        data.pop("name")

        response = self.client.post(
            self.url,
            data,
            format="json",
        )

        self.assertEqual(response.status_code, 400)
    def test_patch_invalid_criticality_is_rejected(self):

        url = reverse(
            "equipment-detail",
            kwargs={"pk": self.equipment.pk},
        )

        response = self.client.patch(
            url,
            {"criticality": 6},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_patch_duplicate_tag_number_is_rejected(self):

        another_equipment = Equipment.objects.create(
            site=self.site_a,
            functional_location=self.location_a,
            equipment_type=self.equipment_type,
            tag_number="TEST-VAL-002",
            name="Another Validation Equipment",
        )

        url = reverse(
            "equipment-detail",
            kwargs={"pk": another_equipment.pk},
        )

        response = self.client.patch(
            url,
            {"tag_number": self.equipment.tag_number},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_patch_invalid_status_is_rejected(self):

        url = reverse(
            "equipment-detail",
            kwargs={"pk": self.equipment.pk},
        )

        response = self.client.patch(
            url,
            {"status": "INVALID_STATUS"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_patch_valid_criticality_is_accepted(self):

        url = reverse(
            "equipment-detail",
            kwargs={"pk": self.equipment.pk},
        )

        response = self.client.patch(
            url,
            {"criticality": 4},
            format="json",
        )

        self.assertEqual(response.status_code, 200)