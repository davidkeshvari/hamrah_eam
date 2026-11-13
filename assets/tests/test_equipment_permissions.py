
from django.test import TestCase
from django.urls import reverse
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from identity.models import UserSiteAccess

from rest_framework.test import APIClient

from organization.models import Organization, Site
from assets.models import (
    FunctionalLocation,
    EquipmentClass,
    EquipmentType,
    Equipment,
)


User = get_user_model()


class EquipmentRBACAPITest(TestCase):

    @classmethod
    def setUpTestData(cls):

        cls.organization = Organization.objects.create(
            code="TEST-RBAC-ORG",
            name="RBAC Test Organization",
        )

        cls.site = Site.objects.create(
            organization=cls.organization,
            code="TEST-RBAC-SITE",
            name="RBAC Test Site",
        )

        cls.location = FunctionalLocation.objects.create(
            site=cls.site,
            code="TEST-RBAC-FL",
            name="RBAC Test Location",
        )

        cls.equipment_class = EquipmentClass.objects.create(
            code="TEST-RBAC-CLASS",
            name="RBAC Test Class",
        )

        cls.equipment_type = EquipmentType.objects.create(
            equipment_class=cls.equipment_class,
            code="TEST-RBAC-TYPE",
            name="RBAC Test Type",
        )

        cls.equipment = Equipment.objects.create(
            site=cls.site,
            functional_location=cls.location,
            equipment_type=cls.equipment_type,
            tag_number="TEST-RBAC-001",
            name="RBAC Test Equipment",
        )

        
        role_permissions = {
            "Administrator": [
                "view_equipment",
                "add_equipment",
                "change_equipment",
                "delete_equipment",
            ],
            "Maintenance Manager": [
                "view_equipment",
                "add_equipment",
                "change_equipment",
            ],
            "Maintenance Engineer": [
                "view_equipment",
                "change_equipment",
            ],
            "Technician": [
                "view_equipment",
            ],
        }

        cls.roles = {}

        for role_name, permissions in role_permissions.items():

            group, _ = Group.objects.get_or_create(
                name=role_name
            )

            permission_objects = Permission.objects.filter(
                content_type__app_label="assets",
                codename__in=permissions,
            )

            group.permissions.set(permission_objects)

            user = User.objects.create_user(
                username="test_" + role_name.lower().replace(" ", "_"),
                password="TestPassword123!",
            )

            user.groups.add(group)

            UserSiteAccess.objects.create(
                user=user,
                site=cls.site,
                is_active=True,
            )

            cls.roles[role_name] = user


    def setUp(self):
        self.url = reverse("equipment-list")

    def test_get_permissions_for_all_roles(self):

        for role_name, user in self.roles.items():

            with self.subTest(role=role_name):

                client = APIClient()
                client.force_authenticate(user=user)

                response = client.get(self.url)

                self.assertEqual(
                    response.status_code,
                    200,
                    f"{role_name} should have GET permission",
                )

    def test_post_permissions_by_role(self):

        expected_status = {
            "Administrator": 201,
            "Maintenance Manager": 201,
            "Maintenance Engineer": 403,
            "Technician": 403,
        }

        for role_name, user in self.roles.items():

            with self.subTest(role=role_name):

                client = APIClient()
                client.force_authenticate(user=user)

                response = client.post(
                    self.url,
                    {
                        "site": str(self.site.pk),
                        "functional_location": str(self.location.pk),
                        "equipment_type": str(self.equipment_type.pk),
                        "tag_number": f"POST-{role_name[:3]}",
                        "name": "RBAC POST Test",
                    },
                    format="json",
                )

                self.assertEqual(
                    response.status_code,
                    expected_status[role_name],
                    f"Unexpected POST permission for {role_name}",
                )

    def test_patch_permissions_by_role(self):

        expected_status = {
            "Administrator": 200,
            "Maintenance Manager": 200,
            "Maintenance Engineer": 200,
            "Technician": 403,
        }

        for role_name, user in self.roles.items():

            with self.subTest(role=role_name):

                client = APIClient()
                client.force_authenticate(user=user)

                response = client.patch(
                    reverse(
                        "equipment-detail",
                        kwargs={"pk": self.equipment.pk},
                    ),
                    {
                        "name": f"Updated by {role_name}",
                    },
                    format="json",
                )

                self.assertEqual(
                    response.status_code,
                    expected_status[role_name],
                    f"Unexpected PATCH permission for {role_name}",
                )

    def test_delete_is_not_supported(self):

        user = self.roles["Administrator"]

        client = APIClient()
        client.force_authenticate(user=user)

        response = client.delete(
            reverse(
                "equipment-detail",
                kwargs={"pk": self.equipment.pk},
            )
        )

        self.assertEqual(response.status_code, 405)
