
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin, GroupAdmin
from django.contrib.auth.models import Group

from identity.models import User, UserSiteAccess


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = (
        "username",
        "employee_no",
        "first_name",
        "last_name",
        "is_active",
        "is_staff",
    )

    search_fields = (
        "username",
        "employee_no",
        "first_name",
        "last_name",
    )


@admin.register(UserSiteAccess)
class UserSiteAccessAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "site",
        "is_active",
        "created_at",
    )

    list_filter = (
        "is_active",
        "site",
    )

    search_fields = (
        "user__username",
        "user__employee_no",
        "site__code",
        "site__name",
    )

    readonly_fields = (
        "id",
        "created_at",
    )

    list_select_related = (
        "user",
        "site",
    )


admin.site.unregister(Group)


@admin.register(Group)
class CustomGroupAdmin(GroupAdmin):
    pass
