
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from .models import (
    WorkOrderTask,
    WorkOrderTaskStatusHistory,
    WorkOrderTaskAssignmentHistory,
    WorkOrderTaskExecutionReport,
    WorkOrderTaskLaborEntry,
    WorkOrderTaskMaterialEntry,
    WorkOrderTaskToolEntry,
    WorkOrderTaskExternalServiceEntry,
)

from identity.models import UserSiteAccess
from work_orders.models import WorkOrder
from maintenance.models import WorkOrderTaskTimeSegment


ALLOWED_TRANSITIONS = {
    WorkOrderTask.Status.NOT_STARTED: {
        WorkOrderTask.Status.IN_PROGRESS,
        WorkOrderTask.Status.SKIPPED,
    },

    WorkOrderTask.Status.IN_PROGRESS: {
        WorkOrderTask.Status.PAUSED,
        WorkOrderTask.Status.COMPLETED,
        WorkOrderTask.Status.SKIPPED,
    },

    WorkOrderTask.Status.PAUSED: {
        WorkOrderTask.Status.IN_PROGRESS,
        WorkOrderTask.Status.SKIPPED,
    },

    WorkOrderTask.Status.COMPLETED: set(),

    WorkOrderTask.Status.SKIPPED: set(),
}


def check_actor_permission(actor, permission):
    if actor is None:
        raise ValidationError("ثبت عملیات نیازمند کاربر است.")

    if not actor.is_active:
        raise ValidationError("کاربر غیرفعال اجازه انجام عملیات ندارد.")

    if not actor.has_perm(permission):
        raise ValidationError(
            "شما مجوز لازم برای انجام این عملیات را ندارید."
        )

def check_actor_site_access(actor, site_id):
    if actor.is_superuser:
        return

    has_access = UserSiteAccess.objects.filter(
        user=actor,
        site_id=site_id,
        is_active=True,
    ).exists()

    if not has_access:
        raise ValidationError(
            "شما به این سایت دسترسی فعال ندارید."
        )

def check_task_operator(task, actor):
    if task.assigned_to is not None and task.assigned_to_id != actor.pk:
        if not actor.has_perm("maintenance.assign_workordertask"):
            raise ValidationError(
                "این فعالیت به تکنسین دیگری تخصیص داده شده است."
            )



@transaction.atomic
def change_task_status(
    *,
    task_id,
    new_status,
    actor=None,
    completion_note="",
    pause_reason_code="",
):
    permission_by_status = {
        WorkOrderTask.Status.IN_PROGRESS:
            "maintenance.start_workordertask",
        WorkOrderTask.Status.COMPLETED:
            "maintenance.complete_workordertask",
        WorkOrderTask.Status.SKIPPED:
            "maintenance.skip_workordertask",
        WorkOrderTask.Status.PAUSED:
            "maintenance.pause_workordertask",
    }

    if new_status not in permission_by_status:
        raise ValidationError("وضعیت جدید برای این عملیات معتبر نیست.")

    check_actor_permission(
        actor,
        permission_by_status[new_status],
    )

    try:
        task = (
            WorkOrderTask.objects
            .select_for_update()
            .get(pk=task_id)
        )
    except WorkOrderTask.DoesNotExist:
        raise ValidationError("فعالیت موردنظر یافت نشد.")

    check_actor_site_access(actor, task.work_order.site_id)

    old_status = task.status

    if new_status == old_status:
        raise ValidationError(
            "وضعیت جدید با وضعیت فعلی یکسان است."
        )

    if new_status not in ALLOWED_TRANSITIONS.get(old_status, set()):
        raise ValidationError(
            f"تغییر وضعیت از {old_status} به {new_status} مجاز نیست."
        )

    check_task_operator(task, actor)

    now = timezone.now()

    if new_status == WorkOrderTask.Status.IN_PROGRESS:
        if task.actual_start is None:
            task.actual_start = now

        if task.assigned_to is None:
            task.assigned_to = actor

        if old_status == WorkOrderTask.Status.NOT_STARTED:
            new_segment = WorkOrderTaskTimeSegment(
                task=task,
                segment_type=WorkOrderTaskTimeSegment.SegmentType.WORK,
                started_at=now,
                started_by=actor,
            )
            new_segment.full_clean()
            new_segment.save()

        elif old_status == WorkOrderTask.Status.PAUSED:
            open_segment = (
                WorkOrderTaskTimeSegment.objects
                .select_for_update()
                .filter(task=task, ended_at__isnull=True)
                .first()
            )

            if (
                open_segment is None
                or open_segment.segment_type
                != WorkOrderTaskTimeSegment.SegmentType.PAUSE
            ):
                raise ValidationError(
                    "بازه توقف باز برای شروع مجدد فعالیت پیدا نشد."
                )

            open_segment.ended_at = now
            open_segment.ended_by = actor
            open_segment.full_clean()
            open_segment.save()

            new_segment = WorkOrderTaskTimeSegment(
                task=task,
                segment_type=WorkOrderTaskTimeSegment.SegmentType.WORK,
                started_at=now,
                started_by=actor,
            )
            new_segment.full_clean()
            new_segment.save()
    elif new_status == WorkOrderTask.Status.PAUSED:
        if not pause_reason_code:
            raise ValidationError("برای توقف فعالیت، ثبت علت توقف الزامی است.")

        if pause_reason_code not in dict(
            WorkOrderTaskTimeSegment.PauseReason.choices
        ):
            raise ValidationError("علت توقف انتخاب‌شده معتبر نیست.")

        open_segment = (
            WorkOrderTaskTimeSegment.objects
            .select_for_update()
            .filter(task=task, ended_at__isnull=True)
            .first()
        )

        if (
            open_segment is None
            or open_segment.segment_type
            != WorkOrderTaskTimeSegment.SegmentType.WORK
        ):
            raise ValidationError("بازه کاری باز برای توقف فعالیت پیدا نشد.")

        open_segment.ended_at = now
        open_segment.ended_by = actor
        open_segment.full_clean()
        open_segment.save()

        pause_segment = WorkOrderTaskTimeSegment(
            task=task,
            segment_type=WorkOrderTaskTimeSegment.SegmentType.PAUSE,
            started_at=now,
            started_by=actor,
            reason_code=pause_reason_code,
        )
        pause_segment.full_clean()
        pause_segment.save()

    elif new_status == WorkOrderTask.Status.COMPLETED:
        if task.actual_start is None:
            raise ValidationError("فعالیت قبل از تکمیل باید شروع شده باشد.")

        open_segment = (
            WorkOrderTaskTimeSegment.objects
            .select_for_update()
            .filter(task=task, ended_at__isnull=True)
            .first()
        )

        if (
            open_segment is None
            or open_segment.segment_type
            != WorkOrderTaskTimeSegment.SegmentType.WORK
        ):
            raise ValidationError("بازه کاری باز برای تکمیل فعالیت پیدا نشد.")

        open_segment.ended_at = now
        open_segment.ended_by = actor
        open_segment.full_clean()
        open_segment.save()

        if task.actual_end is None:
            task.actual_end = now

        task.completed_by = actor
        task.completed_at = now

        if completion_note:
            task.completion_note = completion_note

    elif new_status == WorkOrderTask.Status.SKIPPED:
        if old_status in {
            WorkOrderTask.Status.IN_PROGRESS,
            WorkOrderTask.Status.PAUSED,
        }:
            open_segment = (
                WorkOrderTaskTimeSegment.objects
                .select_for_update()
                .filter(task=task, ended_at__isnull=True)
                .first()
            )

            if open_segment is None:
                raise ValidationError("بازه زمانی باز برای بستن فعالیت پیدا نشد.")

            open_segment.ended_at = now
            open_segment.ended_by = actor
            open_segment.full_clean()
            open_segment.save()

        if task.actual_start and task.actual_end is None:
            task.actual_end = now

        task.completed_by = None
        task.completed_at = None

        if completion_note:
            task.completion_note = completion_note

    task.status = new_status
    task.full_clean()
    task.save()

    WorkOrderTaskStatusHistory.objects.create(
        task=task,
        from_status=old_status,
        to_status=new_status,
        changed_by=actor,
        comment=completion_note,
    )

    return task

@transaction.atomic
def create_work_order_task(
    *,
    work_order_id,
    title,
    actor,
    sequence=None,
    description="",
    planned_duration_minutes=None,
):
    check_actor_permission(
        actor,
        "maintenance.add_workordertask",
    )

    try:
        work_order = (
            WorkOrder.objects
            .select_for_update()
            .get(pk=work_order_id)
        )
    except WorkOrder.DoesNotExist:
        raise ValidationError(
            "دستورکار موردنظر یافت نشد."
        )

    check_actor_site_access(
        actor,
        work_order.site_id,
    )

    if not title or not title.strip():
        raise ValidationError(
            "عنوان فعالیت الزامی است."
        )

    if sequence is None:
        last_sequence = (
            WorkOrderTask.objects
            .filter(work_order=work_order)
            .order_by("-sequence")
            .values_list("sequence", flat=True)
            .first()
        )

        sequence = (last_sequence or 0) + 1

    task = WorkOrderTask(
        work_order=work_order,
        sequence=sequence,
        title=title.strip(),
        description=description,
        planned_duration_minutes=planned_duration_minutes,
        status=WorkOrderTask.Status.NOT_STARTED,
    )

    task.full_clean()
    task.save()

    WorkOrderTaskStatusHistory.objects.create(
        task=task,
        from_status="",
        to_status=WorkOrderTask.Status.NOT_STARTED,
        changed_by=actor,
        comment="ایجاد اولیه فعالیت",
    )

    return task
@transaction.atomic
def assign_task(*, task_id, technician, actor):
    check_actor_permission(
        actor,
        "maintenance.assign_workordertask",
    )

    if technician is None:
        raise ValidationError("انتخاب تکنسین مسئول الزامی است.")

    if not technician.is_active:
        raise ValidationError(
        "امکان تخصیص فعالیت به کاربر غیرفعال وجود ندارد."
    )

    if not technician.groups.filter(
    name="Maintenance Technician"
    ).exists():
        raise ValidationError(
        "کاربر انتخاب‌شده عضو گروه تکنسین‌های تعمیرات نیست."
    )

    try:
        task = (
            WorkOrderTask.objects
            .select_for_update()
            .get(pk=task_id)
        )
    except WorkOrderTask.DoesNotExist:
        raise ValidationError("فعالیت موردنظر یافت نشد.")

    check_actor_site_access(
        actor,
        task.work_order.site_id,
    )

    check_actor_site_access(
        technician,
        task.work_order.site_id,
    )

    if task.status != WorkOrderTask.Status.NOT_STARTED:
        raise ValidationError(
            "فقط فعالیت شروع‌نشده قابل تخصیص یا تغییر مسئول است."
        )

    previous_assignee = task.assigned_to

    task.assigned_to = technician

    task.full_clean()
    task.save(update_fields=["assigned_to", "updated_at"])

    WorkOrderTaskAssignmentHistory.objects.create(
        task=task,
        previous_assignee=previous_assignee,
        new_assignee=technician,
        assigned_by=actor,
    )

    return task

from django.core.exceptions import ValidationError
from django.db import transaction

from work_orders.models import WorkOrder, WorkOrderStatusHistory
def validate_work_order_closure(work_order):
    errors = {}

    tasks = work_order.tasks.all()

    if not tasks.exists():
        errors["tasks"] = (
            "برای بستن Work Order حداقل یک وظیفه تعمیراتی باید وجود داشته باشد."
        )
    else:
        incomplete_tasks = tasks.exclude(status="COMPLETED")

        if incomplete_tasks.exists():
            errors["tasks"] = (
                "تمام وظایف تعمیراتی باید قبل از بستن Work Order تکمیل شده باشند."
            )

        tasks_without_final_approval = []
        tasks_with_empty_work_performed = []

        for task in tasks:
            approved_reports = (
                task.execution_reports.filter(
                    status=WorkOrderTaskExecutionReport.Status.FINAL_APPROVED
                )
            )

            if not approved_reports.exists():
                tasks_without_final_approval.append(task)
                continue

            if not approved_reports.filter(
                work_performed__regex=r"\S"
            ).exists():
                tasks_with_empty_work_performed.append(task)

        if tasks_without_final_approval:
            errors["execution_report"] = (
                "برای تمام وظایف تعمیراتی باید حداقل یک گزارش با تأیید نهایی ثبت شده باشد."
            )

        if tasks_with_empty_work_performed:
            errors["work_performed"] = (
                "گزارش تأییدشده نهایی باید شامل شرح کار انجام‌شده باشد."
            )

    if work_order.status != "COMPLETED":
        errors["status"] = (
            "فقط Work Order با وضعیت COMPLETED می‌تواند بسته شود."
        )

    if errors:
        raise ValidationError(errors)

    return True
@transaction.atomic
def close_work_order(work_order, actor=None, comment=""):
    validate_work_order_closure(work_order)

    old_status = work_order.status

    work_order.status = WorkOrder.Status.CLOSED

    work_order.save(
        update_fields=["status", "updated_at"]
    )

    WorkOrderStatusHistory.objects.create(
        work_order=work_order,
        from_status=old_status,
        to_status=WorkOrder.Status.CLOSED,
        changed_by=actor,
        comment=comment or "بستن دستور کار پس از تکمیل موفق",
    )

    return work_order 


import uuid

from django.db import transaction
from django.utils import timezone

from .models import WorkOrderTaskExecutionReport

@transaction.atomic
def create_task_execution_report(
        *,
        task,
        actor,
        cleaned_data,
    ):
    task = (
        WorkOrderTask.objects
        .select_for_update()
        .select_related("work_order")
        .get(pk=task.pk)
    )

    last_report = (
        WorkOrderTaskExecutionReport.objects
        .filter(task=task)
        .order_by("-submission_round")
        .first()
    )

    if last_report:
        allowed_statuses = [
            WorkOrderTaskExecutionReport.Status.SUPERVISOR_RETURNED,
            WorkOrderTaskExecutionReport.Status.FINAL_RETURNED,
        ]

        if last_report.status not in allowed_statuses:
            raise ValidationError(
                "برای این فعالیت گزارش دیگری در گردش است یا گزارش قبلی تأیید نهایی شده است."
            )

    last_round = (
        last_report.submission_round
        if last_report
        else 0
    )

    submission_round = last_round + 1

    report_number = (
        f"ER-{timezone.now():%Y%m%d}-"
        f"{uuid.uuid4().hex[:8].upper()}"
    )

    report = WorkOrderTaskExecutionReport.objects.create(
        task=task,
        report_number=report_number,
        reported_by=actor,
        submission_round=submission_round,
        status=WorkOrderTaskExecutionReport.Status.SUBMITTED,
        submitted_at=timezone.now(),
        **cleaned_data,
    )

    return report




@transaction.atomic
def review_task_execution_report_by_supervisor(
        *,
        report_id,
        actor,
        approve,
        comment="",
    ):
    try:
        report = (
            WorkOrderTaskExecutionReport.objects
            .select_for_update()
            .select_related(
                "task",
                "task__work_order",
            )
            .get(pk=report_id)
        )
    except WorkOrderTaskExecutionReport.DoesNotExist:
        raise ValidationError("گزارش اجرای فعالیت یافت نشد.")

    check_actor_permission(
        actor,
        "maintenance.view_task_performance_report",
    )

    check_actor_site_access(
        actor,
        report.task.work_order.site_id,
    )

    work_order = report.task.work_order

    if (
        work_order.maintenance_supervisor_id != actor.pk
    ):
        raise ValidationError(
            "فقط سرپرست نگهداری تعیین‌شده برای این دستورکار "
            "می‌تواند گزارش را بررسی کند."
        )

    if report.status != WorkOrderTaskExecutionReport.Status.SUBMITTED:
        raise ValidationError(
            "فقط گزارش‌های ارسال‌شده قابل بررسی توسط سرپرست هستند."
        )

    if not approve and not comment.strip():
        raise ValidationError(
            "در صورت برگشت گزارش، ثبت نظر سرپرست الزامی است."
        )

    now = timezone.now()

    report.supervisor_reviewed_by = actor
    report.supervisor_reviewed_at = now
    report.supervisor_comment = comment.strip()

    if approve:
        report.status = (
            WorkOrderTaskExecutionReport.Status.SUPERVISOR_APPROVED
        )
    else:
        report.status = (
            WorkOrderTaskExecutionReport.Status.SUPERVISOR_RETURNED
        )

    report.save(
        update_fields=[
            "status",
            "supervisor_reviewed_by",
            "supervisor_reviewed_at",
            "supervisor_comment",
            "updated_at",
        ]
    )

    return report

@transaction.atomic
def review_task_execution_report_by_final_approver(
        *,
        report_id,
        actor,
        approve,
        comment="",
    ):
    try:
        report = (
            WorkOrderTaskExecutionReport.objects
            .select_for_update()
            .select_related(
                "task",
                "task__work_order",
            )
            .get(pk=report_id)
        )
    except WorkOrderTaskExecutionReport.DoesNotExist:
        raise ValidationError("گزارش اجرای فعالیت یافت نشد.")

    check_actor_permission(
        actor,
        "maintenance.view_task_performance_report",
    )

    check_actor_site_access(
        actor,
        report.task.work_order.site_id,
    )

    work_order = report.task.work_order

    if work_order.final_approver_id != actor.pk:
        raise ValidationError(
            "فقط تأییدکننده نهایی تعیین‌شده برای این دستورکار "
            "می‌تواند گزارش را بررسی کند."
        )

    if (
        report.status
        != WorkOrderTaskExecutionReport.Status.SUPERVISOR_APPROVED
    ):
        raise ValidationError(
            "فقط گزارش‌های تأییدشده توسط سرپرست، "
            "قابل بررسی نهایی هستند."
        )

    if not approve and not comment.strip():
        raise ValidationError(
            "در صورت برگشت گزارش، ثبت نظر تأییدکننده نهایی الزامی است."
        )

    now = timezone.now()

    report.final_reviewed_by = actor
    report.final_reviewed_at = now
    report.final_comment = comment.strip()

    if approve:
        report.status = (
            WorkOrderTaskExecutionReport.Status.FINAL_APPROVED
        )
    else:
        report.status = (
            WorkOrderTaskExecutionReport.Status.FINAL_RETURNED
        )

    report.save(
        update_fields=[
            "status",
            "final_reviewed_by",
            "final_reviewed_at",
            "final_comment",
            "updated_at",
        ]
    )

    return report
    
@transaction.atomic
def create_task_labor_entry(
    *,
    task,
    actor,
    cleaned_data,
):
    entry = WorkOrderTaskLaborEntry.objects.create(
        task=task,
        user=actor,
        **cleaned_data,
    )

    return entry        

@transaction.atomic
def create_task_material_entry(
    *,
    task,
    actor,
    cleaned_data,
):
    entry = WorkOrderTaskMaterialEntry.objects.create(
        task=task,
        **cleaned_data,
    )

    return entry    

@transaction.atomic
def create_task_tool_entry(*, task, actor, cleaned_data):
    entry = WorkOrderTaskToolEntry.objects.create(
        task=task,
        **cleaned_data,
    )
    return entry    

@transaction.atomic
def create_task_external_service_entry(
    *,
    task,
    actor,
    cleaned_data,
):
    entry = WorkOrderTaskExternalServiceEntry.objects.create(
        task=task,
        **cleaned_data,
    )
    return entry    
