
from django.contrib import admin
from django.db import transaction
from .models import WorkRequest, WorkRequestStatusHistory


class WorkRequestStatusHistoryInline(admin.TabularInline):
    model = WorkRequestStatusHistory

    extra = 0

    fields = (
        "from_status",
        "to_status",
        "changed_by",
        "comment",
        "created_at",
    )

    readonly_fields = (
        "from_status",
        "to_status",
        "changed_by",
        "comment",
        "created_at",
    )

    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(WorkRequest)
class WorkRequestAdmin(admin.ModelAdmin):

    list_display = (
        "request_number",
        "title",
        "site",
        "equipment",
        "request_type",
        "priority",
        "status",
        "requested_by",
        "requested_at",
    )

    list_filter = (
        "status",
        "priority",
        "request_type",
        "site",
    )

    search_fields = (
        "request_number",
        "title",
        "description",
        "equipment__tag_number",
        "site__name",
        "requested_by__username",
    )

    readonly_fields = (
        "id",
        "request_number",
        "status",
        "requested_at",
        "created_at",
        "updated_at",
    )

    date_hierarchy = "requested_at"

    ordering = ("-requested_at",)

    inlines = [WorkRequestStatusHistoryInline]
    
    def save_model(self, request, obj, form, change):
        with transaction.atomic():

            if not change:
                obj.full_clean(exclude=["request_number"])

            super().save_model(request, obj, form, change)

            if not change:
                WorkRequestStatusHistory.objects.create(
                    work_request=obj,
                    from_status="",
                    to_status=obj.status,
                    changed_by=request.user,
                    comment="ثبت اولیه درخواست از طریق پنل مدیریت",
                )
    fieldsets = (
        ("اطلاعات اصلی درخواست", {
            "fields": (
                "id",
                "request_number",
                "site",
                "equipment",
                "functional_location",
                "title",
                "description",
            )
        }),
        ("مشخصات درخواست", {
            "fields": (
                "request_type",
                "priority",
                "needed_by",
                "status",
            )
        }),
        ("ثبت و بررسی", {
            "fields": (
                "requested_by",
                "requested_at",
                "reviewed_by",
                "reviewed_at",
                "review_comment",
                "rejection_reason",
            )
        }),
        ("اطلاعات سیستمی", {
            "fields": (
                "created_at",
                "updated_at",
            )
        }),
    )
