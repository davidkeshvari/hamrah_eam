
from django.db import transaction

from assets.models import Equipment


@transaction.atomic
def create_equipment(**data):
    """
    Create an equipment record after model validation.
    """

    equipment = Equipment(**data)

    equipment.full_clean()

    equipment.save()

    return equipment


@transaction.atomic
def update_equipment(equipment_id, **data):
    """
    Update an existing equipment record after model validation.
    """

    equipment = (
        Equipment.objects
        .select_for_update()
        .get(pk=equipment_id)
    )

    # Only concrete, editable model fields are allowed.
    allowed_fields = {
        field.name
        for field in equipment._meta.concrete_fields
        if (
            field.editable
            and not field.primary_key
            and not field.auto_created
        )
    }

    for field, value in data.items():

        if field not in allowed_fields:
            raise ValueError(
                f"Field '{field}' is not allowed for update."
            )

        setattr(equipment, field, value)

    # Run field, model, unique and constraint validation.
    equipment.full_clean()

    equipment.save()

    return equipment
