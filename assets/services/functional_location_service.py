
from django.db import transaction

from assets.models import FunctionalLocation


@transaction.atomic
def create_functional_location(**data):
    """
    Create a Functional Location after model validation.
    """

    location = FunctionalLocation(**data)

    location.full_clean()

    location.save()

    return location


@transaction.atomic
def update_functional_location(location_id, **data):
    """
    Update an existing Functional Location after model validation.
    """

    location = (
        FunctionalLocation.objects
        .select_for_update()
        .get(pk=location_id)
    )

    # Only concrete, editable model fields are allowed.
    allowed_fields = {
        field.name
        for field in location._meta.concrete_fields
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

        setattr(location, field, value)

    # Validate fields, hierarchy and database constraints.
    location.full_clean()

    location.save()

    return location
