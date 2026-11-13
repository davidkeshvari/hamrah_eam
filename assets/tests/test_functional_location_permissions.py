
from django.test import TestCase
from django.urls import reverse
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission

from rest_framework.test import APIClient

from organization.models import Organization, Site
from identity.models import UserSiteAccess
from assets.models import FunctionalLocation


User = get_user_model()


class FunctionalLocationRBACAPITest(TestCase):

    @classmethod
    def setUpTestData(cls):

        cls.organization = Organization.objects.create(
            code="TEST-FLRBAC-ORG",
            name="Functional Location RBAC Organization",
        )

        cls.site = Site.objects.create(
            organization=cls.organization,
            code="TEST-FLRBAC-SITE",
            name="Functional Location RBAC Site",
        )

        cls.location = FunctionalLocation.objects.create(
            site=cls.site,
            code="TEST-FLRBAC-001",
            name="RBAC Functional Location",
        )

        role_permissions = {
            "Administrator": [
                "view_functionallocation",
                "add_functionallocation",
                "change_functionallocation",
                "delete_functionallocation",
            ],
            "Maintenance Manager": [
                "view_functionallocation",
                "add_functionallocation",
                "change_functionallocation",
            ],
            "Maintenance Engineer": [
                "view_functionallocation",
                "change_functionallocation",
            ],
            "Technician": [
                "view_functionallocation",
            ],
        }

        cls.roles = {}

        for role_name, permissions in role_permissions.items():

            group = Group.objects.create(
                name="FL RBAC " + role_name
            )

            permission_objects = Permission.objects.filter(
                content_type__app_label="assets",
                codename__in=permissions,
            )

            group.permissions.set(permission_objects)

            user = User.objects.create_user(
                username="fl_rbac_" + role_name.lower().replace(" ", "_"),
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
        self.url = reverse("functional-location-list")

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
                        "code": "POST-" + role_name[:3],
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
                        "functional-location-detail",
                        kwargs={"pk": self.location.pk},
                    ),
                    {
                        "name": "Updated by " + role_name,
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
                "functional-location-detail",
                kwargs={"pk": self.location.pk},
            )
        )

        self.assertEqual(response.status_code, 405)
