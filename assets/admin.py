
from django.contrib import admin

from .models import (
    FunctionalLocation,
    EquipmentClass,
    EquipmentType,
    Equipment,
)


@admin.register(FunctionalLocation)
class FunctionalLocationAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "name",
        "site",
        "parent",
        "is_active",
    )

    search_fields = (
        "code",
        "name",
        "name_en",
    )

    list_filter = (
        "site",
        "is_active",
    )

    autocomplete_fields = (
        "site",
        "parent",
    )

    list_select_related = (
        "site",
        "parent",
    )

    list_per_page = 30

    readonly_fields = (
        "created_at",
        "updated_at",
    )

    fieldsets = (
        ("Identification", {
            "fields": (
                "code",
                "name",
                "name_en",
            )
        }),
        ("Location Structure", {
            "fields": (
                "site",
                "parent",
            )
        }),
        ("Additional Information", {
            "fields": (
                "description",
                "is_active",
            )
        }),
        ("System Information", {
            "fields": (
                "created_at",
                "updated_at",
            ),
            "classes": ("collapse",),
        }),
    )


@admin.register(EquipmentClass)
class EquipmentClassAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "name",
        "is_active",
    )

    search_fields = (
        "code",
        "name",
        "name_en",
    )

    list_filter = (
        "is_active",
    )

    list_per_page = 30

    

    fieldsets = (
        ("Identification", {
            "fields": (
                "code",
                "name",
                "name_en",
            )
        }),
        ("Additional Information", {
            "fields": (
                "description",
                "is_active",
            )
        }),
    )


@admin.register(EquipmentType)
class EquipmentTypeAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "name",
        "equipment_class",
        "is_active",
    )

    search_fields = (
        "code",
        "name",
        "name_en",
        "equipment_class__name",
        "equipment_class__code",
    )

    list_filter = (
        "equipment_class",
        "is_active",
    )

    autocomplete_fields = (
        "equipment_class",
    )

    list_select_related = (
        "equipment_class",
    )

    list_per_page = 30

    

    fieldsets = (
        ("Identification", {
            "fields": (
                "code",
                "name",
                "name_en",
            )
        }),
        ("Classification", {
            "fields": (
                "equipment_class",
            )
        }),
        ("Additional Information", {
            "fields": (
                "description",
                "is_active",
            )
        }),
        
    )


@admin.register(Equipment)
class EquipmentAdmin(admin.ModelAdmin):
    list_display = (
        "tag_number",
        "name",
        "site",
        "functional_location",
        "equipment_type",
        "status",
        "criticality",
        "is_active",
    )

    search_fields = (
        "tag_number",
        "name",
        "name_en",
        "manufacturer",
        "model_number",
        "serial_number",
    )

    list_filter = (
        "site",
        "status",
        "equipment_type",
        "criticality",
        "is_active",
    )

    autocomplete_fields = (
        "site",
        "functional_location",
        "equipment_type",
    )

    list_select_related = (
        "site",
        "functional_location",
        "equipment_type",
    )

    list_per_page = 30

    date_hierarchy = "created_at"

    ordering = (
        "site",
        "tag_number",
    )

    readonly_fields = (
        "created_at",
        "updated_at",
    )

    fieldsets = (
        ("Equipment Identification", {
            "fields": (
                "tag_number",
                "name",
                "name_en",
            )
        }),
        ("Classification and Location", {
            "fields": (
                "site",
                "functional_location",
                "equipment_type",
            )
        }),
        ("Technical Information", {
            "fields": (
                "manufacturer",
                "model_number",
                "serial_number",
                "installation_date",
            )
        }),
        ("Operational Information", {
            "fields": (
                "status",
                "criticality",
                "is_active",
            )
        }),
        ("Description", {
            "fields": (
                "description",
            ),
            "classes": ("collapse",),
        }),
        ("System Information", {
            "fields": (
                "created_at",
                "updated_at",
            ),
            "classes": ("collapse",),
        }),
    )
