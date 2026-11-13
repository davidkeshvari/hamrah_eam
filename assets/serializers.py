
from django.core.exceptions import ValidationError as DjangoValidationError

from rest_framework import serializers

from assets.models import Equipment
from assets.services.equipment_service import (
    create_equipment,
    update_equipment,
)


class EquipmentSerializer(serializers.ModelSerializer):

    class Meta:
        model = Equipment

        fields = [
            "id",
            "site",
            "functional_location",
            "equipment_type",
            "tag_number",
            "name",
            "name_en",
            "manufacturer",
            "model_number",
            "serial_number",
            "installation_date",
            "status",
            "criticality",
            "description",
            "is_active",
            "created_at",
            "updated_at",
        ]

        read_only_fields = [
            "id",
            "created_at",
            "updated_at",
        ]

    def create(self, validated_data):
        try:
            return create_equipment(**validated_data)

        except DjangoValidationError as exc:
            if hasattr(exc, "message_dict"):
                raise serializers.ValidationError(exc.message_dict)

            raise serializers.ValidationError(exc.messages)

    def update(self, instance, validated_data):
        try:
            return update_equipment(
                instance.pk,
                **validated_data
            )

        except DjangoValidationError as exc:
            if hasattr(exc, "message_dict"):
                raise serializers.ValidationError(exc.message_dict)

            raise serializers.ValidationError(exc.messages)

from assets.models import FunctionalLocation
from assets.services.functional_location_service import (
    create_functional_location,
    update_functional_location,
)


class FunctionalLocationSerializer(serializers.ModelSerializer):

    class Meta:
        model = FunctionalLocation
        fields = [
            "id",
            "site",
            "parent",
            "code",
            "name",
            "name_en",
            "description",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "created_at",
            "updated_at",
        ]

    def create(self, validated_data):
        try:
            return create_functional_location(**validated_data)
        except DjangoValidationError as exc:
            if hasattr(exc, "message_dict"):
                raise serializers.ValidationError(exc.message_dict)
            raise serializers.ValidationError(exc.messages)

    def update(self, instance, validated_data):
        try:
            return update_functional_location(
                instance.pk,
                **validated_data
            )
        except DjangoValidationError as exc:
            if hasattr(exc, "message_dict"):
                raise serializers.ValidationError(exc.message_dict)
            raise serializers.ValidationError(exc.messages)
