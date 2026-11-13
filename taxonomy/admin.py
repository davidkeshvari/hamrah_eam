from django.contrib import admin

from .models import TaxonomyCode


@admin.register(TaxonomyCode)
class TaxonomyCodeAdmin(admin.ModelAdmin):
    list_display = (
        "taxonomy_type",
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
        "taxonomy_type",
        "is_active",
    )