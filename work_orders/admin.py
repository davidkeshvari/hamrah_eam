
from django.contrib import admin

from .models import (
    WorkOrder,
    WorkOrderNumberSequence,
    WorkOrderStatusHistory,
)


class WorkOrderStatusHistoryInline(admin.TabularInline):
    model = WorkOrderStatusHistory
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


@admin.register(WorkOrder)
class WorkOrderAdmin(admin.ModelAdmin):

    list_display = (
        "work_order_number",
        "title",
        "site",
        "equipment",
        "work_type",
        "priority",
        "status",
        "planned_start",
        "created_at",
    )

    list_filter = (
        "site",
        "work_type",
        "priority",
        "status",
    )

    search_fields = (
        "work_order_number",
        "title",
        "description",
        "equipment__tag_number",
    )

    readonly_fields = (
        "id",
        "work_order_number",
        "status",
        "created_at",
        "updated_at",
    )

    inlines = [
        WorkOrderStatusHistoryInline,
    ]

    date_hierarchy = "created_at"

    list_per_page = 25

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

@admin.register(WorkOrderNumberSequence)
class WorkOrderNumberSequenceAdmin(admin.ModelAdmin):

    list_display = (
        "year",
        "last_number",
    )

    readonly_fields = (
        "year",
        "last_number",
    )
