
from rest_framework import mixins, viewsets
from rest_framework.filters import SearchFilter, OrderingFilter
from rest_framework.exceptions import PermissionDenied
from assets.models import FunctionalLocation
from assets.serializers import FunctionalLocationSerializer
from assets.permissions import FunctionalLocationModelPermissions
from assets.permissions import EquipmentModelPermissions
from assets.models import Equipment
from assets.serializers import EquipmentSerializer
from identity.models import UserSiteAccess


class EquipmentViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):

    serializer_class = EquipmentSerializer

    permission_classes = [EquipmentModelPermissions]

    filter_backends = [
        SearchFilter,
        OrderingFilter,
    ]

    search_fields = [
        "tag_number",
        "name",
        "name_en",
        "serial_number",
        "manufacturer",
    ]

    ordering_fields = [
        "tag_number",
        "name",
        "status",
        "criticality",
        "created_at",
        "updated_at",
    ]

    ordering = [
        "site",
        "tag_number",
    ]

    def get_queryset(self):

        queryset = Equipment.objects.select_related(
            "site",
            "functional_location",
            "equipment_type",
        )

        user = self.request.user

        if user.is_superuser:
            return queryset

        allowed_site_ids = UserSiteAccess.objects.filter(
            user=user,
            is_active=True,
        ).values_list(
            "site_id",
            flat=True,
        )

        return queryset.filter(
            site_id__in=allowed_site_ids,
        )

    def perform_create(self, serializer):

        user = self.request.user

        if user.is_superuser:
            serializer.save()
            return

        allowed = UserSiteAccess.objects.filter(
            user=user,
            site=serializer.validated_data["site"],
            is_active=True,
        ).exists()

        if not allowed:
            raise PermissionDenied(
                "You do not have access to this site."
            )

        serializer.save()

    def perform_update(self, serializer):

        user = self.request.user

        if user.is_superuser:
            serializer.save()
            return

        allowed = UserSiteAccess.objects.filter(
            user=user,
            site=serializer.validated_data.get(
                "site",
                serializer.instance.site,
            ),
            is_active=True,
        ).exists()

        if not allowed:
            raise PermissionDenied(
                "You do not have access to this site."
            )

        serializer.save()

class FunctionalLocationViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = FunctionalLocationSerializer
    permission_classes = [FunctionalLocationModelPermissions]

    filter_backends = [SearchFilter, OrderingFilter]
    search_fields = ["code", "name", "name_en"]
    ordering_fields = ["code", "name", "created_at", "updated_at"]
    ordering = ["site", "code"]

    def get_queryset(self):
        queryset = FunctionalLocation.objects.select_related(
            "site", "parent"
        )

        user = self.request.user

        if user.is_superuser:
            return queryset

        allowed_site_ids = UserSiteAccess.objects.filter(
            user=user,
            is_active=True,
        ).values_list("site_id", flat=True)

        return queryset.filter(site_id__in=allowed_site_ids)

    def perform_create(self, serializer):
        user = self.request.user

        if user.is_superuser:
            serializer.save()
            return

        allowed = UserSiteAccess.objects.filter(
            user=user,
            site=serializer.validated_data["site"],
            is_active=True,
        ).exists()

        if not allowed:
            raise PermissionDenied(
                "You do not have access to this site."
            )

        serializer.save()

    def perform_update(self, serializer):
        user = self.request.user

        if user.is_superuser:
            serializer.save()
            return

        target_site = serializer.validated_data.get(
            "site",
            serializer.instance.site,
        )

        allowed = UserSiteAccess.objects.filter(
            user=user,
            site=target_site,
            is_active=True,
        ).exists()

        if not allowed:
            raise PermissionDenied(
                "You do not have access to this site."
            )

        serializer.save()
