from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from work_orders.rules import WORK_ORDER_TRANSITIONS
from work_requests.models import (
    WorkRequest,
    WorkRequestStatusHistory,
)
from work_orders.services import REQUEST_TYPE_MAPPING
from work_orders.models import (
    WorkOrder,
    WorkOrderStatusHistory,
)

from maintenance.models import (
    WorkOrderTask,
    WorkOrderTaskStatusHistory,
    WorkOrderTaskAssignmentHistory,
    WorkOrderTaskTimeSegment,
    WorkOrderTaskExecutionReport,
    WorkOrderTaskLaborEntry,
    WorkOrderTaskMaterialEntry,
    WorkOrderTaskToolEntry,
    WorkOrderTaskExternalServiceEntry,
)

from .validators import validate_status_transition


# ==========================================================
# WORK REQUEST
# ==========================================================

class WorkRequestService:

    TRANSITIONS = {
        WorkRequest.Status.NEW: {
            WorkRequest.Status.UNDER_REVIEW,
            WorkRequest.Status.CANCELLED,
        },

        WorkRequest.Status.UNDER_REVIEW: {
            WorkRequest.Status.APPROVED,
            WorkRequest.Status.REJECTED,
            WorkRequest.Status.RETURNED,
            WorkRequest.Status.CANCELLED,
        },

        WorkRequest.Status.RETURNED: {
            WorkRequest.Status.UNDER_REVIEW,
            WorkRequest.Status.CANCELLED,
        },

        WorkRequest.Status.APPROVED: {
            WorkRequest.Status.CONVERTED,
            WorkRequest.Status.CANCELLED,
        },

        WorkRequest.Status.REJECTED: set(),

        WorkRequest.Status.CONVERTED: set(),

        WorkRequest.Status.CANCELLED: set(),
    }

    @staticmethod
    @transaction.atomic
    def submit(request, user, comment=""):

        validate_status_transition(
            request.status,
            WorkRequest.Status.UNDER_REVIEW,
            WorkRequestService.TRANSITIONS,
        )

        old_status = request.status

        request.status = WorkRequest.Status.UNDER_REVIEW
        request.reviewed_by = None
        request.reviewed_at = None
        request.review_comment = comment

        request.save(
            update_fields=[
                "status",
                "reviewed_by",
                "reviewed_at",
                "review_comment",
                "updated_at",
            ]
        )

        WorkRequestStatusHistory.objects.create(
            work_request=request,
            from_status=old_status,
            to_status=request.status,
            changed_by=user,
            comment=comment,
        )

        return request

    @staticmethod
    @transaction.atomic
    def approve(request, user, comment=""):

        validate_status_transition(
            request.status,
            WorkRequest.Status.APPROVED,
            WorkRequestService.TRANSITIONS,
        )

        old_status = request.status

        request.status = WorkRequest.Status.APPROVED
        request.reviewed_by = user
        request.reviewed_at = timezone.now()
        request.review_comment = comment

        request.save(
            update_fields=[
                "status",
                "reviewed_by",
                "reviewed_at",
                "review_comment",
                "updated_at",
            ]
        )

        WorkRequestStatusHistory.objects.create(
            work_request=request,
            from_status=old_status,
            to_status=request.status,
            changed_by=user,
            comment=comment,
        )

        return request

    @staticmethod
    @transaction.atomic
    def reject(request, user, reason):

        if not reason:
            raise ValidationError(
                "علت رد درخواست الزامی است."
            )

        validate_status_transition(
            request.status,
            WorkRequest.Status.REJECTED,
            WorkRequestService.TRANSITIONS,
        )

        old_status = request.status

        request.status = WorkRequest.Status.REJECTED
        request.reviewed_by = user
        request.reviewed_at = timezone.now()
        request.rejection_reason = reason

        request.save(
            update_fields=[
                "status",
                "reviewed_by",
                "reviewed_at",
                "rejection_reason",
                "updated_at",
            ]
        )

        WorkRequestStatusHistory.objects.create(
            work_request=request,
            from_status=old_status,
            to_status=request.status,
            changed_by=user,
            comment=reason,
        )

        return request

    @staticmethod
    @transaction.atomic
    def return_for_revision(request, user, comment):

        if not comment:
            raise ValidationError(
                "توضیحات بازگشت برای اصلاح الزامی است."
            )

        validate_status_transition(
            request.status,
            WorkRequest.Status.RETURNED,
            WorkRequestService.TRANSITIONS,
        )

        old_status = request.status

        request.status = WorkRequest.Status.RETURNED
        request.reviewed_by = user
        request.reviewed_at = timezone.now()
        request.review_comment = comment

        request.save(
            update_fields=[
                "status",
                "reviewed_by",
                "reviewed_at",
                "review_comment",
                "updated_at",
            ]
        )

        WorkRequestStatusHistory.objects.create(
            work_request=request,
            from_status=old_status,
            to_status=request.status,
            changed_by=user,
            comment=comment,
        )

        return request


# ==========================================================
# WORK ORDER
# ==========================================================

class WorkOrderService:

    TRANSITIONS = WORK_ORDER_TRANSITIONS

    @staticmethod
    @transaction.atomic
    def create_from_request(
        request,
        user,
    ):

        if request.status != WorkRequest.Status.APPROVED:
            raise ValidationError(
                "فقط درخواست کار تأییدشده "
                "می‌تواند به دستور کار تبدیل شود."
            )

        if hasattr(request, "work_order"):
            raise ValidationError(
                "برای این درخواست قبلاً دستور کار ایجاد شده است."
            )

        work_order = WorkOrder(
            source_request=request,
            site=request.site,
            equipment=request.equipment,
            functional_location=request.functional_location,
            title=request.title,
            description=request.description,
            work_type=REQUEST_TYPE_MAPPING[request.request_type],
            priority=request.priority,
            status=WorkOrder.Status.DRAFT,
            created_by=user,
        )

        work_order.full_clean()
        work_order.save()

        old_status = request.status

        request.status = WorkRequest.Status.CONVERTED
        request.save(
            update_fields=[
                "status",
                "updated_at",
            ]
        )

        WorkRequestStatusHistory.objects.create(
            work_request=request,
            from_status=old_status,
            to_status=WorkRequest.Status.CONVERTED,
            changed_by=user,
            comment=(
                f"تبدیل به دستور کار "
                f"{work_order.work_order_number}"
            ),
        )

        WorkOrderStatusHistory.objects.create(
            work_order=work_order,
            from_status="",
            to_status=WorkOrder.Status.DRAFT,
            changed_by=user,
            comment="ایجاد از درخواست کار",
        )

        return work_order

    @staticmethod
    @transaction.atomic
    def change_status(
        work_order,
        target_status,
        user,
        comment="",
    ):

        validate_status_transition(
            work_order.status,
            target_status,
            WorkOrderService.TRANSITIONS,
        )

        old_status = work_order.status

        work_order.status = target_status

        update_fields = [
            "status",
            "updated_at",
        ]

        if target_status == WorkOrder.Status.IN_PROGRESS:
            if not work_order.actual_start:
                work_order.actual_start = timezone.now()
                update_fields.append("actual_start")

        if target_status == WorkOrder.Status.COMPLETED:
            if not work_order.actual_start:
                raise ValidationError(
                    "بدون ثبت زمان شروع واقعی، تکمیل دستور کار مجاز نیست."
                )

            if not work_order.actual_end:
                work_order.actual_end = timezone.now()
                update_fields.append("actual_end")

        work_order.save(update_fields=update_fields)

        WorkOrderStatusHistory.objects.create(
            work_order=work_order,
            from_status=old_status,
            to_status=target_status,
            changed_by=user,
            comment=comment,
        )

        return work_order

    @staticmethod
    def approve(work_order, user, comment=""):
        return WorkOrderService.change_status(
            work_order,
            WorkOrder.Status.PLANNED,
            user,
            comment,
        )

    @staticmethod
    def release(work_order, user, comment=""):
        return WorkOrderService.change_status(
            work_order,
            WorkOrder.Status.RELEASED,
            user,
            comment,
        )

    @staticmethod
    def start(work_order, user, comment=""):
        return WorkOrderService.change_status(
            work_order,
            WorkOrder.Status.IN_PROGRESS,
            user,
            comment,
        )

    @staticmethod
    def hold(work_order, user, comment=""):
        if not comment:
            raise ValidationError(
                "علت توقف موقت الزامی است."
            )

        return WorkOrderService.change_status(
            work_order,
            WorkOrder.Status.ON_HOLD,
            user,
            comment,
        )

    @staticmethod
    def resume(work_order, user, comment=""):
        return WorkOrderService.change_status(
            work_order,
            WorkOrder.Status.IN_PROGRESS,
            user,
            comment,
        )

    @staticmethod
    @transaction.atomic
    def complete(work_order, user, comment=""):

        tasks = work_order.tasks.all()

        incomplete_tasks = tasks.exclude(
            status__in=[
                WorkOrderTask.Status.COMPLETED,
                WorkOrderTask.Status.SKIPPED,
            ]
        )

        if incomplete_tasks.exists():
            raise ValidationError(
                "تمام فعالیت‌های دستور کار "
                "باید تکمیل یا رد شده باشند."
            )

        return WorkOrderService.change_status(
            work_order,
            WorkOrder.Status.COMPLETED,
            user,
            comment,
        )

    @staticmethod
    def close(work_order, user, comment=""):
        return WorkOrderService.change_status(
            work_order,
            WorkOrder.Status.CLOSED,
            user,
            comment,
        )

    @staticmethod
    def cancel(work_order, user, reason):

        if not reason:
            raise ValidationError(
                "علت لغو دستور کار الزامی است."
            )

        return WorkOrderService.change_status(
            work_order,
            WorkOrder.Status.CANCELLED,
            user,
            reason,
        )


# ==========================================================
# TASK
# ==========================================================

class WorkOrderTaskService:

    TRANSITIONS = {
        WorkOrderTask.Status.NOT_STARTED: {
            WorkOrderTask.Status.IN_PROGRESS,
            WorkOrderTask.Status.SKIPPED,
        },

        WorkOrderTask.Status.IN_PROGRESS: {
            WorkOrderTask.Status.COMPLETED,
            WorkOrderTask.Status.PAUSED,
        },

        WorkOrderTask.Status.PAUSED: {
            WorkOrderTask.Status.IN_PROGRESS,
            WorkOrderTask.Status.SKIPPED,
        },

        WorkOrderTask.Status.COMPLETED: set(),

        WorkOrderTask.Status.SKIPPED: set(),
    }

    @staticmethod
    @transaction.atomic
    def assign(task, user, assignee, comment=""):

        previous = task.assigned_to

        task.assigned_to = assignee
        task.save(
            update_fields=[
                "assigned_to",
                "updated_at",
            ]
        )

        WorkOrderTaskAssignmentHistory.objects.create(
            task=task,
            previous_assignee=previous,
            new_assignee=assignee,
            assigned_by=user,
            comment=comment,
        )

        return task

    @staticmethod
    @transaction.atomic
    def start(task, user, comment=""):

        validate_status_transition(
            task.status,
            WorkOrderTask.Status.IN_PROGRESS,
            WorkOrderTaskService.TRANSITIONS,
        )

        now = timezone.now()

        old_status = task.status

        task.status = WorkOrderTask.Status.IN_PROGRESS

        if not task.actual_start:
            task.actual_start = now

        task.save(
            update_fields=[
                "status",
                "actual_start",
                "updated_at",
            ]
        )

        WorkOrderTaskTimeSegment.objects.create(
            task=task,
            segment_type=(
                WorkOrderTaskTimeSegment.SegmentType.WORK
            ),
            started_at=now,
            started_by=user,
        )

        WorkOrderTaskStatusHistory.objects.create(
            task=task,
            from_status=old_status,
            to_status=task.status,
            changed_by=user,
            comment=comment,
        )

        return task

    @staticmethod
    @transaction.atomic
    def pause(
        task,
        user,
        reason_code,
        comment="",
    ):

        if not reason_code:
            raise ValidationError(
                "علت توقف فعالیت الزامی است."
            )

        validate_status_transition(
            task.status,
            WorkOrderTask.Status.PAUSED,
            WorkOrderTaskService.TRANSITIONS,
        )

        now = timezone.now()

        open_segment = (
            task.time_segments
            .filter(ended_at__isnull=True)
            .first()
        )

        if open_segment:
            open_segment.ended_at = now
            open_segment.ended_by = user
            open_segment.save(
                update_fields=[
                    "ended_at",
                    "ended_by",
                ]
            )

        old_status = task.status

        task.status = WorkOrderTask.Status.PAUSED

        task.save(
            update_fields=[
                "status",
                "updated_at",
            ]
        )

        WorkOrderTaskTimeSegment.objects.create(
            task=task,
            segment_type=(
                WorkOrderTaskTimeSegment.SegmentType.PAUSE
            ),
            started_at=now,
            started_by=user,
            reason_code=reason_code,
            note=comment,
        )

        WorkOrderTaskStatusHistory.objects.create(
            task=task,
            from_status=old_status,
            to_status=task.status,
            changed_by=user,
            comment=comment,
        )

        return task

    @staticmethod
    @transaction.atomic
    def resume(task, user, comment=""):
        if task.status != WorkOrderTask.Status.PAUSED:
            raise ValidationError(
                "فقط فعالیت متوقف‌شده می‌تواند ادامه یابد."
            )

        validate_status_transition(
            task.status,
            WorkOrderTask.Status.IN_PROGRESS,
            WorkOrderTaskService.TRANSITIONS,
        )

        now = timezone.now()

        open_segment = (
            task.time_segments
            .filter(ended_at__isnull=True)
            .first()
        )

        if open_segment:
            open_segment.ended_at = now
            open_segment.ended_by = user
            open_segment.save(
                update_fields=["ended_at", "ended_by"]
            )

        old_status = task.status
        task.status = WorkOrderTask.Status.IN_PROGRESS

        task.save(
            update_fields=[
                "status",
                "updated_at",
            ]
        )

        WorkOrderTaskTimeSegment.objects.create(
            task=task,
            segment_type=WorkOrderTaskTimeSegment.SegmentType.WORK,
            started_at=now,
            started_by=user,
        )

        WorkOrderTaskStatusHistory.objects.create(
            task=task,
            from_status=old_status,
            to_status=task.status,
            changed_by=user,
            comment=comment,
        )

        return task

    @staticmethod
    @transaction.atomic
    def complete(task, user, note=""):

        validate_status_transition(
            task.status,
            WorkOrderTask.Status.COMPLETED,
            WorkOrderTaskService.TRANSITIONS,
        )

        now = timezone.now()

        open_segment = (
            task.time_segments
            .filter(ended_at__isnull=True)
            .first()
        )

        if open_segment:
            open_segment.ended_at = now
            open_segment.ended_by = user
            open_segment.save(
                update_fields=[
                    "ended_at",
                    "ended_by",
                ]
            )

        old_status = task.status

        task.status = WorkOrderTask.Status.COMPLETED
        task.actual_end = now
        task.completed_by = user
        task.completed_at = now
        task.completion_note = note

        task.save(
            update_fields=[
                "status",
                "actual_end",
                "completed_by",
                "completed_at",
                "completion_note",
                "updated_at",
            ]
        )

        WorkOrderTaskStatusHistory.objects.create(
            task=task,
            from_status=old_status,
            to_status=task.status,
            changed_by=user,
            comment=note,
        )

        return task

    @staticmethod
    @transaction.atomic
    def skip(task, user, reason):

        if not reason:
            raise ValidationError(
                "علت انجام‌نشدن فعالیت الزامی است."
            )

        validate_status_transition(
            task.status,
            WorkOrderTask.Status.SKIPPED,
            WorkOrderTaskService.TRANSITIONS,
        )

        old_status = task.status

        task.status = WorkOrderTask.Status.SKIPPED
        task.completion_note = reason

        task.save(
            update_fields=[
                "status",
                "completion_note",
                "updated_at",
            ]
        )

        WorkOrderTaskStatusHistory.objects.create(
            task=task,
            from_status=old_status,
            to_status=task.status,
            changed_by=user,
            comment=reason,
        )

        return task


# ==========================================================
# EXECUTION ENTRIES
# ==========================================================

class ExecutionService:

    @staticmethod
    @transaction.atomic
    def add_labor(
        task,
        user,
        *,
        hours=None,
        hourly_rate=0,
        start_time=None,
        end_time=None,
        description="",
    ):

        entry = WorkOrderTaskLaborEntry(
            task=task,
            user=user,
            hours=hours,
            hourly_rate=hourly_rate,
            start_time=start_time,
            end_time=end_time,
            description=description,
        )

        entry.full_clean()
        entry.save()

        return entry

    @staticmethod
    @transaction.atomic
    def add_material(
        task,
        material_code,
        material_name,
        quantity,
        unit,
        unit_cost=0,
        description="",
    ):

        entry = WorkOrderTaskMaterialEntry(
            task=task,
            material_code=material_code,
            material_name=material_name,
            quantity=quantity,
            unit=unit,
            unit_cost=unit_cost,
            description=description,
        )

        entry.full_clean()
        entry.save()

        return entry

    @staticmethod
    @transaction.atomic
    def add_tool(
        task,
        tool_code,
        tool_name,
        quantity=1,
        unit="عدد",
        description="",
    ):

        entry = WorkOrderTaskToolEntry(
            task=task,
            tool_code=tool_code,
            tool_name=tool_name,
            quantity=quantity,
            unit=unit,
            description=description,
        )

        entry.full_clean()
        entry.save()

        return entry

    @staticmethod
    @transaction.atomic
    def add_external_service(
        task,
        service_provider,
        service_description,
        quantity=1,
        unit="خدمت",
        unit_cost=0,
        reference_number="",
        description="",
    ):

        entry = WorkOrderTaskExternalServiceEntry(
            task=task,
            service_provider=service_provider,
            service_description=service_description,
            quantity=quantity,
            unit=unit,
            unit_cost=unit_cost,
            reference_number=reference_number,
            description=description,
        )

        entry.full_clean()
        entry.save()

        return entry

    @staticmethod
    @transaction.atomic
    def create_execution_report(
        task,
        user,
        report_number,
        work_performed,
        findings="",
        failure_mode=None,
        failure_mechanism=None,
        failure_cause=None,
        failure_effect=None,
        maintenance_action=None,
        equipment_condition_after="",
    ):

        report = WorkOrderTaskExecutionReport(
            task=task,
            report_number=report_number,
            reported_by=user,
            work_performed=work_performed,
            findings=findings,
            failure_mode=failure_mode,
            failure_mechanism=failure_mechanism,
            failure_cause=failure_cause,
            failure_effect=failure_effect,
            maintenance_action=maintenance_action,
            equipment_condition_after=(
                equipment_condition_after
            ),
        )

        report.full_clean()
        report.save()

        return report


# ==========================================================
# WORK MANAGEMENT APPLICATION SERVICE
# ==========================================================

from django.core.exceptions import ValidationError
from django.db import transaction

from work_requests.models import WorkRequest
from work_orders.models import WorkOrder
from maintenance.models import WorkOrderTask

class WorkManagementService:
    """
    Application layer:
    - Site-level authorization
    - Transaction management
    - Object locking
    - Workflow orchestration
    """

    # ------------------------------------------------------
    # WORK REQUEST
    # ------------------------------------------------------

    @staticmethod
    @transaction.atomic
    def submit_request(*, request_id, actor, comment=""):
        work_request = (
            WorkRequest.objects
            .select_for_update()
            .get(pk=request_id)
        )

        ensure_user_can_access_work_request(
            actor,
            work_request,
        )

        return WorkRequestService.submit(
            work_request,
            actor,
            comment,
        )

    @staticmethod
    @transaction.atomic
    def approve_request(*, request_id, actor, comment=""):
        work_request = (
            WorkRequest.objects
            .select_for_update()
            .get(pk=request_id)
        )

        ensure_user_can_access_work_request(
            actor,
            work_request,
        )

        return WorkRequestService.approve(
            work_request,
            actor,
            comment,
        )

    @staticmethod
    @transaction.atomic
    def reject_request(*, request_id, actor, reason):
        work_request = (
            WorkRequest.objects
            .select_for_update()
            .get(pk=request_id)
        )

        ensure_user_can_access_work_request(
            actor,
            work_request,
        )

        return WorkRequestService.reject(
            work_request,
            actor,
            reason,
        )

    @staticmethod
    @transaction.atomic
    def return_request_for_revision(
        *,
        request_id,
        actor,
        comment,
    ):
        work_request = (
            WorkRequest.objects
            .select_for_update()
            .get(pk=request_id)
        )

        ensure_user_can_access_work_request(
            actor,
            work_request,
        )

        return WorkRequestService.return_for_revision(
            work_request,
            actor,
            comment,
        )

    @staticmethod
    @transaction.atomic
    def convert_request_to_work_order(
        *,
        request_id,
        actor,
    ):
        work_request = (
            WorkRequest.objects
            .select_for_update()
            .get(pk=request_id)
        )

        

        return WorkOrderService.create_from_request(
            work_request,
            actor,
        )

    # ------------------------------------------------------
    # WORK ORDER
    # ------------------------------------------------------

    @staticmethod
    @transaction.atomic
    def plan_work_order(
        *,
        work_order_id,
        actor,
        planned_start=None,
        planned_end=None,
    ):
        work_order = (
            WorkOrder.objects
            .select_for_update()
            .get(pk=work_order_id)
        )

        

        if planned_start is not None:
            work_order.planned_start = planned_start

        if planned_end is not None:
            work_order.planned_end = planned_end

        if planned_start is not None or planned_end is not None:
            work_order.full_clean(
                exclude=[
                    "work_order_number",
                    "source_request",
                ]
            )

            work_order.save(
                update_fields=[
                    "planned_start",
                    "planned_end",
                    "updated_at",
                ]
            )

        return WorkOrderService.approve(
            work_order,
            actor,
        )

    @staticmethod
    @transaction.atomic
    def release_work_order(*, work_order_id, actor):
        work_order = (
            WorkOrder.objects
            .select_for_update()
            .get(pk=work_order_id)
        )

        

        return WorkOrderService.release(
            work_order,
            actor,
        )

    @staticmethod
    @transaction.atomic
    def start_work_order(*, work_order_id, actor):
        work_order = (
            WorkOrder.objects
            .select_for_update()
            .get(pk=work_order_id)
        )

        

        return WorkOrderService.start(
            work_order,
            actor,
        )

    @staticmethod
    @transaction.atomic
    def hold_work_order(
        *,
        work_order_id,
        actor,
        reason,
    ):
        work_order = (
            WorkOrder.objects
            .select_for_update()
            .get(pk=work_order_id)
        )

        

        return WorkOrderService.hold(
            work_order,
            actor,
            reason,
        )

    @staticmethod
    @transaction.atomic
    def resume_work_order(
        *,
        work_order_id,
        actor,
        comment="",
    ):
        work_order = (
            WorkOrder.objects
            .select_for_update()
            .get(pk=work_order_id)
        )

        

        return WorkOrderService.resume(
            work_order,
            actor,
            comment,
        )

    @staticmethod
    @transaction.atomic
    def complete_work_order(
        *,
        work_order_id,
        actor,
        comment="",
    ):
        work_order = (
            WorkOrder.objects
            .select_for_update()
            .get(pk=work_order_id)
        )

        

        if comment:
            return WorkOrderService.complete(
                work_order,
                actor,
                comment,
            )

        return WorkOrderService.complete(
            work_order,
            actor,
        )

    @staticmethod
    @transaction.atomic
    def close_work_order(
        *,
        work_order_id,
        actor,
        comment="",
    ):
        work_order = (
            WorkOrder.objects
            .select_for_update()
            .get(pk=work_order_id)
        )

        

        if comment:
            return WorkOrderService.close(
                work_order,
                actor,
                comment,
            )

        return WorkOrderService.close(
            work_order,
            actor,
        )

    @staticmethod
    @transaction.atomic
    def cancel_work_order(
        *,
        work_order_id,
        actor,
        reason,
    ):
        work_order = (
            WorkOrder.objects
            .select_for_update()
            .get(pk=work_order_id)
        )

        

        return WorkOrderService.cancel(
            work_order,
            actor,
            reason,
        )

    # ------------------------------------------------------
    # WORK ORDER TASKS
    # ------------------------------------------------------

    @staticmethod
    @transaction.atomic
    def assign_task(
        *,
        task_id,
        actor,
        assignee,
        comment="",
    ):
        task = (
            WorkOrderTask.objects
            .select_for_update()
            .select_related("work_order")
            .get(pk=task_id)
        )

        

        return WorkOrderTaskService.assign(
            task,
            actor,
            assignee,
            comment,
        )

    @staticmethod
    @transaction.atomic
    def start_task(*, task_id, actor, comment=""):
        task = (
            WorkOrderTask.objects
            .select_for_update()
            .select_related("work_order")
            .get(pk=task_id)
        )

        

        return WorkOrderTaskService.start(
            task,
            actor,
            comment,
        )

    @staticmethod
    @transaction.atomic
    def pause_task(
        *,
        task_id,
        actor,
        reason_code,
        comment="",
    ):
        task = (
            WorkOrderTask.objects
            .select_for_update()
            .select_related("work_order")
            .get(pk=task_id)
        )

        

        return WorkOrderTaskService.pause(
            task,
            actor,
            reason_code,
            comment,
        )

    @staticmethod
    @transaction.atomic
    def resume_task(*, task_id, actor, comment=""):
        task = (
            WorkOrderTask.objects
            .select_for_update()
            .select_related("work_order")
            .get(pk=task_id)
        )

        

        return WorkOrderTaskService.resume(
            task,
            actor,
            comment,
        )

    @staticmethod
    @transaction.atomic
    def complete_task(*, task_id, actor, note=""):
        task = (
            WorkOrderTask.objects
            .select_for_update()
            .select_related("work_order")
            .get(pk=task_id)
        )

        

        return WorkOrderTaskService.complete(
            task,
            actor,
            note,
        )

    @staticmethod
    @transaction.atomic
    def skip_task(*, task_id, actor, reason):
        task = (
            WorkOrderTask.objects
            .select_for_update()
            .select_related("work_order")
            .get(pk=task_id)
        )

        

        return WorkOrderTaskService.skip(
            task,
            actor,
            reason,
        )