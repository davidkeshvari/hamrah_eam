
from django.contrib import admin

from .models import Organization, Site, Department


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "name",
        "name_en",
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

    readonly_fields = (
        "created_at",
        "updated_at",
    )

    fieldsets = (
        ("Organization Identification", {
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
        ("System Information", {
            "fields": (
                "created_at",
                "updated_at",
            ),
            "classes": ("collapse",),
        }),
    )


@admin.register(Site)
class SiteAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "name",
        "organization",
        "city",
        "is_active",
    )

    search_fields = (
        "code",
        "name",
        "name_en",
        "city",
        "organization__name",
        "organization__code",
    )

    list_filter = (
        "organization",
        "is_active",
    )

    autocomplete_fields = (
        "organization",
    )

    list_select_related = (
        "organization",
    )

    list_per_page = 30

    readonly_fields = (
        "created_at",
        "updated_at",
    )

    fieldsets = (
        ("Site Identification", {
            "fields": (
                "code",
                "name",
                "name_en",
            )
        }),
        ("Organization", {
            "fields": (
                "organization",
            )
        }),
        ("Location Information", {
            "fields": (
                "city",
                "address",
            )
        }),
        ("Additional Information", {
            "fields": (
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


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "name",
        "site",
        "is_active",
    )

    search_fields = (
        "code",
        "name",
        "name_en",
        "site__name",
        "site__code",
    )

    list_filter = (
        "site",
        "is_active",
    )

    autocomplete_fields = (
        "site",
    )

    list_select_related = (
        "site",
    )

    list_per_page = 30

    readonly_fields = (
        "created_at",
        "updated_at",
    )

    fieldsets = (
        ("Department Identification", {
            "fields": (
                "code",
                "name",
                "name_en",
            )
        }),
        ("Organization Structure", {
            "fields": (
                "site",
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
