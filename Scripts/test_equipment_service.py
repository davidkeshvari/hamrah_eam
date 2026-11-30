
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.db import transaction

from assets.models import Equipment
from organization.models import Site

from assets.services.equipment_service import (
    create_equipment,
    update_equipment,
)


class RollbackTest(Exception):
    pass


print("\n========== EQUIPMENT SERVICE TESTS ==========\n")

base = Equipment.objects.get(tag_number="P-101")
initial_count = Equipment.objects.count()

test_tag = f"SVC-TEST-{uuid4().hex[:8]}"

# TEST 1, 2, 3
try:
    with transaction.atomic():

        equipment = create_equipment(
            site=base.site,
            functional_location=base.functional_location,
            equipment_type=base.equipment_type,
            tag_number=test_tag,
            name="Service Layer Test Equipment",
            status=Equipment.Status.ACTIVE,
            criticality=3,
            is_active=True,
        )

        print("TEST 1 - Create valid equipment: PASSED")

        updated = update_equipment(
            equipment.pk,
            name="Updated Service Test Equipment",
        )

        assert updated.name == "Updated Service Test Equipment"
        print("TEST 2 - Update valid equipment: PASSED")

        try:
            update_equipment(equipment.pk, id=base.pk)
        except ValueError:
            print("TEST 3 - Reject protected field: PASSED")
        else:
            raise AssertionError("Protected field was accepted.")

        raise RollbackTest()

except RollbackTest:
    print("Test transaction rolled back successfully.")


# TEST 4
other_site = Site.objects.exclude(pk=base.site_id).first()

if other_site is None:
    print("TEST 4 - SKIPPED: No second Site exists.")
else:
    try:
        create_equipment(
            site=other_site,
            functional_location=base.functional_location,
            equipment_type=base.equipment_type,
            tag_number=f"SVC-INVALID-{uuid4().hex[:8]}",
            name="Invalid Service Test Equipment",
            status=Equipment.Status.ACTIVE,
            criticality=3,
        )
    except ValidationError as error:
        assert "functional_location" in error.message_dict
        print("TEST 4 - Reject mismatched Site: PASSED")
    else:
        raise AssertionError("Mismatched Site was accepted.")


# Final verification
final_count = Equipment.objects.count()

assert initial_count == final_count

print("Database record count unchanged:", final_count)
print("\n========== ALL TESTS COMPLETED ==========\n")
