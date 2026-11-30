
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import transaction
from django.urls import reverse

from rest_framework.test import APIClient
from rest_framework import status

from identity.models import UserSiteAccess
from organization.models import Site
from assets.models import Equipment, FunctionalLocation, EquipmentType


class RollbackTestData(Exception):
    pass


print("\nTEST: Equipment Site Isolation")

User = get_user_model()

try:
    with transaction.atomic():

        # -------------------------------------------------
        # 1. Load existing data
        # -------------------------------------------------

        site1 = Site.objects.get(code="SITE-01")
        site2 = Site.objects.get(code="TEST-SITE")

        equipment_type = EquipmentType.objects.get(
            code="CEN-PUMP"
        )

        existing_equipment = Equipment.objects.get(
            tag_number="API-TEST-001"
        )

        other_site_equipment_id = None

        list_url = reverse("equipment-list")

        detail_url = reverse(
            "equipment-detail",
            kwargs={"pk": existing_equipment.pk}
        )

        # -------------------------------------------------
        # 2. Create temporary Functional Location
        # -------------------------------------------------

        fl_site1 = FunctionalLocation.objects.create(
            site=site1,
            code="SITE-ISO-TEMP",
            name="Temporary Isolation Location",
        )

        # -------------------------------------------------
        # 3. Create temporary users
        # -------------------------------------------------

        manager = User.objects.create_user(
            username="site_iso_manager"
        )

        no_access_user = User.objects.create_user(
            username="site_iso_no_access"
        )

        manager_group = Group.objects.get(
            name="Maintenance Manager"
        )

        manager.groups.add(manager_group)
        no_access_user.groups.add(manager_group)

        UserSiteAccess.objects.create(
            user=manager,
            site=site2,
            is_active=True,
        )

        # -------------------------------------------------
        # 4. Manager: GET allowed site
        # -------------------------------------------------

        client = APIClient()
        client.defaults["HTTP_HOST"] = "localhost"
        client.force_authenticate(user=manager)

        print("\nManager: GET list")

        response = client.get(list_url)

        print("GET:", response.status_code)

        assert response.status_code == status.HTTP_200_OK

        results = (
            response.data["results"]
            if isinstance(response.data, dict)
            and "results" in response.data
            else response.data
        )

        print("Visible equipment count:", len(results))

        assert len(results) == 2

        # -------------------------------------------------
        # 5. Superuser creates equipment in SITE-01
        # -------------------------------------------------

        superuser = User.objects.get(username="david")

        admin_client = APIClient()
        admin_client.defaults["HTTP_HOST"] = "localhost"
        admin_client.force_authenticate(user=superuser)

        payload_site1 = {
            "site": str(site1.pk),
            "functional_location": str(fl_site1.pk),
            "equipment_type": str(equipment_type.pk),
            "tag_number": "SITE-ISO-SUPERUSER-TEMP",
            "name": "Temporary Site Isolation Equipment",
            "status": "ACTIVE",
        }

        print("\nSuperuser: POST SITE-01")

        response = admin_client.post(
            list_url,
            payload_site1,
            format="json",
        )

        print("POST:", response.status_code)

        assert response.status_code == status.HTTP_201_CREATED

        other_site_equipment_id = response.data["id"]

        # -------------------------------------------------
        # 6. Manager cannot see equipment in SITE-01
        # -------------------------------------------------

        other_site_url = reverse(
            "equipment-detail",
            kwargs={"pk": other_site_equipment_id}
        )

        print("\nManager: GET equipment from SITE-01")

        response = client.get(other_site_url)

        print("GET:", response.status_code)

        assert response.status_code == status.HTTP_404_NOT_FOUND

        # -------------------------------------------------
        # 7. Manager creates equipment in allowed site
        # -------------------------------------------------

        payload_allowed = {
            "site": str(site2.pk),
            "functional_location": str(
                existing_equipment.functional_location_id
            ),
            "equipment_type": str(equipment_type.pk),
            "tag_number": "SITE-ISO-ALLOWED-TEMP",
            "name": "Temporary Allowed Equipment",
            "status": "ACTIVE",
        }

        print("\nManager: POST TEST-SITE")

        response = client.post(
            list_url,
            payload_allowed,
            format="json",
        )

        print("POST:", response.status_code)

        assert response.status_code == status.HTTP_201_CREATED

        # -------------------------------------------------
        # 8. Manager cannot create equipment in SITE-01
        # -------------------------------------------------

        denied_payload = {
            **payload_site1,
            "tag_number": "SITE-ISO-DENIED-TEMP",
        }

        print("\nManager: POST SITE-01")

        response = client.post(
            list_url,
            denied_payload,
            format="json",
        )

        print("POST:", response.status_code)

        assert response.status_code == status.HTTP_403_FORBIDDEN

        # -------------------------------------------------
        # 9. Manager can update allowed equipment
        # -------------------------------------------------

        print("\nManager: PATCH allowed equipment")

        response = client.patch(
            detail_url,
            {"name": "Temporary Site Isolation Update"},
            format="json",
        )

        print("PATCH:", response.status_code)

        assert response.status_code == status.HTTP_200_OK

        # -------------------------------------------------
        # 10. Manager cannot transfer equipment to SITE-01
        # -------------------------------------------------

        print("\nManager: PATCH transfer to SITE-01")

        response = client.patch(
            detail_url,
            {
                "site": str(site1.pk),
                "functional_location": str(fl_site1.pk),
            },
            format="json",
        )

        print("PATCH:", response.status_code)

        assert response.status_code == status.HTTP_403_FORBIDDEN

        # -------------------------------------------------
        # 11. User without site assignment
        # -------------------------------------------------

        no_access_client = APIClient()
        no_access_client.defaults["HTTP_HOST"] = "localhost"
        no_access_client.force_authenticate(user=no_access_user)

        print("\nUser without Site assignment: GET list")

        response = no_access_client.get(list_url)

        print("GET:", response.status_code)

        assert response.status_code == status.HTTP_200_OK

        results = (
            response.data["results"]
            if isinstance(response.data, dict)
            and "results" in response.data
            else response.data
        )

        print("Visible equipment count:", len(results))

        assert len(results) == 0

        # -------------------------------------------------
        # 12. Superuser can see all equipment
        # -------------------------------------------------

        print("\nSuperuser: GET list")

        response = admin_client.get(list_url)

        print("GET:", response.status_code)

        assert response.status_code == status.HTTP_200_OK

        # -------------------------------------------------
        # 13. Rollback
        # -------------------------------------------------

        print("\nALL SITE ISOLATION TESTS PASSED")

        raise RollbackTestData()

except RollbackTestData:
    print("Temporary users, access records and equipment rolled back.")

print(
    "\nFinal UserSiteAccess count:",
    UserSiteAccess.objects.count()
)

print(
    "Final Equipment count:",
    Equipment.objects.count()
)

print("\nSITE ISOLATION TEST COMPLETED")
