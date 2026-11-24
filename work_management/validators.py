from django.core.exceptions import ValidationError


def validate_required(value, field_name):
    if value is None or value == "":
        raise ValidationError(
            {field_name: "این مقدار الزامی است."}
        )


def validate_positive(value, field_name):
    if value is None or value <= 0:
        raise ValidationError(
            {field_name: "مقدار باید بیشتر از صفر باشد."}
        )


def validate_status_transition(
    current_status,
    target_status,
    allowed_transitions,
):
    allowed = allowed_transitions.get(current_status, set())

    if target_status not in allowed:
        raise ValidationError(
            f"تغییر وضعیت از "
            f"'{current_status}' "
            f"به "
            f"'{target_status}' "
            f"مجاز نیست."
        )