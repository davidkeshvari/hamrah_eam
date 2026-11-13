
from django.contrib import admin

from .models import (
    WorkOrderTask,
    WorkOrderTaskTimeSegment,
)


class WorkOrderTaskTimeSegmentInline(admin.TabularInline):
    model = WorkOrderTaskTimeSegment
    extra = 0
    can_delete = False

    fields = (
        "segment_type",
        "started_at",
        "ended_at",
        "started_by",
        "ended_by",
        "reason_code",
        "note",
    )

    readonly_fields = fields


@admin.register(WorkOrderTask)
class WorkOrderTaskAdmin(admin.ModelAdmin):

    list_display = (
        "sequence",
        "title",
        "work_order",
        "status",
        "assigned_to",
        "work_duration",
        "pause_duration",
        "elapsed_duration",
    )

    list_filter = (
        "status",
    )

    search_fields = (
        "title",
        "work_order__work_order_number",
    )

    readonly_fields = (
        "work_duration",
        "pause_duration",
        "elapsed_duration",
    )

    inlines = (
        WorkOrderTaskTimeSegmentInline,
    )

    @admin.display(description="Work Duration")
    def work_duration(self, obj):
        return self.format_duration(
            obj.total_work_duration_seconds
        )

    @admin.display(description="Pause Duration")
    def pause_duration(self, obj):
        return self.format_duration(
            obj.total_pause_duration_seconds
        )

    @admin.display(description="Elapsed Duration")
    def elapsed_duration(self, obj):
        return self.format_duration(
            obj.total_elapsed_duration_seconds
        )

    @staticmethod
    def format_duration(seconds):
        hours, remainder = divmod(seconds, 3600)
        minutes, seconds = divmod(remainder, 60)

        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
