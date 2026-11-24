
from datetime import date, timedelta
from unittest.mock import patch
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from calendar import monthrange
from .models import PMPlan, PMPlanVersion
from organization.models import Site

from .models import (
    JobPlanRevision,
    PMOccurrence,
    PMPlan,
    PMPlanTarget,
    PMPlanVersion,
)
from work_orders.models import WorkOrder
from maintenance.models import WorkOrderTask
import calendar



def _add_months(base_date, months):
    total_months = (
        base_date.year * 12
        + (base_date.month - 1)
        + months
    )

    year = total_months // 12
    month = total_months % 12 + 1

    last_day = calendar.monthrange(year, month)[1]
    day = min(base_date.day, last_day)

    return base_date.replace(
        year=year,
        month=month,
        day=day,
    )


def _add_years(base_date, years):
    try:
        return base_date.replace(
            year=base_date.year + years
        )
    except ValueError:
        # February 29 -> February 28
        return base_date.replace(
            year=base_date.year + years,
            month=2,
            day=28,
        )


def _add_frequency(
    base_date,
    frequency_value,
    frequency_unit,
):
    if frequency_unit == PMPlanVersion.FrequencyUnit.DAY:
        return base_date + timedelta(
            days=frequency_value
        )

    if frequency_unit == PMPlanVersion.FrequencyUnit.WEEK:
        return base_date + timedelta(
            weeks=frequency_value
        )

    if frequency_unit == PMPlanVersion.FrequencyUnit.MONTH:
        return _add_months(
            base_date,
            frequency_value,
        )

    if frequency_unit == PMPlanVersion.FrequencyUnit.YEAR:
        return _add_years(
            base_date,
            frequency_value,
        )

    raise ValidationError({
        "frequency_unit": (
            "واحد تناوب برنامه تعمیرات پیشگیرانه معتبر نیست."
        )
    })

@transaction.atomic
def create_pm_plan_with_first_version(
    *,
    site,
    code,
    name,
    job_plan_revision,
    frequency_value,
    frequency_unit,
    start_date,
    equipment=None,
    functional_location=None,
    schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
    target_scope=PMPlanVersion.TargetScope.EXACT,
    lead_time_days=0,
    name_en="",
    plan_description="",
    version_description="",
):
    """
    Create a PMPlan and its first DRAFT version atomically.

    If either record fails validation or saving, the entire
    transaction is rolled back.
    """

    # 1. Lock and reload the Site.
    try:
        locked_site = (
            Site.objects
            .select_for_update()
            .get(pk=site.pk)
        )
    except Site.DoesNotExist:
        raise ValidationError({
            "site": "Site انتخاب‌شده وجود ندارد."
        })

    # 2. Lock and reload the JobPlanRevision.
    try:
        locked_revision = (
            JobPlanRevision.objects
            .select_for_update()
            .select_related("job_plan")
            .get(pk=job_plan_revision.pk)
        )
    except JobPlanRevision.DoesNotExist:
        raise ValidationError({
            "job_plan_revision": "نسخه دستورالعمل انتخاب‌شده وجود ندارد."
        })

    # 3. Create the stable PMPlan identity.
    pm_plan = PMPlan(
        site=locked_site,
        code=code,
        name=name,
        name_en=name_en,
        description=plan_description,
    )

    pm_plan.full_clean()
    pm_plan.save()

    # 4. Create the first version as DRAFT.
    first_version = PMPlanVersion(
        pm_plan=pm_plan,
        version_number=1,
        job_plan_revision=locked_revision,
        equipment=equipment,
        functional_location=functional_location,
        schedule_method=schedule_method,
        frequency_value=frequency_value,
        frequency_unit=frequency_unit,
        start_date=start_date,
        lead_time_days=lead_time_days,
        target_scope=target_scope,
        status=PMPlanVersion.Status.DRAFT,
        description=version_description,
    )

    first_version.full_clean()
    first_version.save()

    return pm_plan, first_version
    
@transaction.atomic
def create_next_pm_plan_version(*, pm_plan):
    """
    Create the next DRAFT version of an existing PMPlan.

    Configuration is copied from the latest version.
    Historical targets, occurrences and work orders
    are not copied.
    """

    # 1. Lock the PMPlan to prevent concurrent version creation.
    try:
        locked_plan = (
            PMPlan.objects
            .select_for_update()
            .get(pk=pm_plan.pk)
        )
    except PMPlan.DoesNotExist:
        raise ValidationError({
            "pm_plan": "برنامه PM انتخاب‌شده وجود ندارد."
        })

    # 2. Check whether a DRAFT version already exists.
    if PMPlanVersion.objects.filter(
        pm_plan=locked_plan,
        status=PMPlanVersion.Status.DRAFT,
    ).exists():
        raise ValidationError({
            "status": "این برنامه از قبل یک نسخه پیش‌نویس دارد."
        })

    # 3. Find the latest version.
    latest_version = (
        PMPlanVersion.objects
        .select_for_update()
        .filter(pm_plan=locked_plan)
        .order_by("-version_number")
        .first()
    )

    if latest_version is None:
        raise ValidationError({
            "pm_plan": "برای این برنامه هنوز نسخه‌ای ثبت نشده است."
        })

    # 4. Create the next version by copying configuration.
    new_version = PMPlanVersion(
        pm_plan=locked_plan,
        version_number=latest_version.version_number + 1,
        job_plan_revision=latest_version.job_plan_revision,
        equipment=latest_version.equipment,
        functional_location=latest_version.functional_location,
        schedule_method=latest_version.schedule_method,
        frequency_value=latest_version.frequency_value,
        frequency_unit=latest_version.frequency_unit,
        start_date=latest_version.start_date,
        lead_time_days=latest_version.lead_time_days,
        target_scope=latest_version.target_scope,
        description=latest_version.description,
        status=PMPlanVersion.Status.DRAFT,
    )

    # 5. Validate and save.
    new_version.full_clean()
    new_version.save()

    return new_version

@transaction.atomic
def activate_pm_plan_version(
    *,
    pm_plan_version,
    effective_from=None,
    activated_by=None,
):
    """
    Activate a DRAFT PMPlanVersion atomically.

    Rules:
    - Only DRAFT versions can be activated.
    - The activation date cannot be in the future.
    - The version must pass its model validation as ACTIVE.
    - Any existing ACTIVE version of the same PMPlan is
      superseded atomically.
    - The previous ACTIVE version receives an effective_to date.
    """

    # 1. Lock the PMPlanVersion.
    try:
        version = (
    PMPlanVersion.objects
    .select_for_update()
    .get(pk=pm_plan_version.pk)
)
    except PMPlanVersion.DoesNotExist:
        raise ValidationError({
            "pm_plan_version": (
                "نسخه برنامه تعمیرات پیشگیرانه وجود ندارد."
            )
        })

    # 2. Only DRAFT can be activated.
    if version.status != PMPlanVersion.Status.DRAFT:
        raise ValidationError({
            "status": (
                "فقط نسخه DRAFT قابل فعال‌سازی است."
            )
        })

    # 3. Determine effective_from.
    #
    # If the caller does not explicitly provide an activation date,
    # use the PMPlanVersion start_date.
    #
    # This keeps the activation date aligned with the version's
    # planned start date and avoids replacing it with the actual
    # system date.

    today = timezone.localdate()

    if effective_from is None:
        effective_from = today

    if effective_from > today:
        raise ValidationError({
            "effective_from": (
                "تاریخ شروع اعتبار هنگام فعال‌سازی "
                "نمی‌تواند در آینده باشد."
            )
        })

    # 4. Lock the PMPlan itself.
    pm_plan = (
        PMPlan.objects
        .select_for_update()
        .get(pk=version.pm_plan_id)
    )

    # 5. Find and lock the current ACTIVE version.
    current_active = (
        PMPlanVersion.objects
        .select_for_update()
        .filter(
            pm_plan=pm_plan,
            status=PMPlanVersion.Status.ACTIVE,
        )
        .exclude(pk=version.pk)
        .first()
    )

    # 6. If there is an ACTIVE version, supersede it.
    if current_active is not None:
        if (
        current_active.effective_from
        and effective_from < current_active.effective_from
        ):
            raise ValidationError({
                "effective_from": (
                    "تاریخ فعال‌سازی نسخه جدید نمی‌تواند "
                    "قبل از تاریخ شروع نسخه فعال فعلی باشد."
                )
            })

        if effective_from == current_active.effective_from:
            previous_effective_to = effective_from
        else:
            previous_effective_to = effective_from - timedelta(days=1)

        current_active.status = PMPlanVersion.Status.SUPERSEDED
        current_active.effective_to = previous_effective_to

        current_active.full_clean()
        current_active.save(
            update_fields=[
                "status",
                "effective_to",
                "updated_at",
            ]
        )

    # 7. Activate the new version.
    version.status = PMPlanVersion.Status.ACTIVE
    version.effective_from = effective_from
    version.effective_to = None
    version.activated_at = timezone.now()

    # Let PMPlanVersion.clean() perform the domain validation.
    version.full_clean()

    version.save()

    return version   

@transaction.atomic
def create_pm_plan_target(
    *,
    pm_plan_version,
    anchor_date,
    next_due_date=None,
    equipment=None,
    functional_location=None,
    matched_functional_location=None,
    is_active=True,
):
    """
    Create a PMPlanTarget for a PMPlanVersion.

    Target validation is delegated to PMPlanTarget.full_clean().
    """

    if next_due_date is None:
        next_due_date = anchor_date

    target = PMPlanTarget(
        pm_plan_version=pm_plan_version,
        equipment=equipment,
        functional_location=functional_location,
        matched_functional_location=matched_functional_location,
        anchor_date=anchor_date,
        next_due_date=next_due_date,
        is_active=is_active,
    )

    target.full_clean()
    target.save()

    return target

@transaction.atomic
def create_pm_occurrence(
    *,
    pm_plan_target,
    due_date,
):
    """
    Create a PMOccurrence for an ACTIVE PMPlanVersion.

    The JobPlanRevision is inherited from the PMPlanVersion
    and cannot be supplied independently.
    """

    # 1. Lock the PM target.
    try:
        target = (
            PMPlanTarget.objects
            .select_for_update()
            .select_related("pm_plan_version")
            .get(pk=pm_plan_target.pk)
        )
    except PMPlanTarget.DoesNotExist:
        raise ValidationError({
            "pm_plan_target": (
                "هدف برنامه تعمیرات پیشگیرانه وجود ندارد."
            )
        })

    # 2. Get the PM version.
    version = target.pm_plan_version

    # 3. Only ACTIVE versions can generate occurrences.
    if version.status != PMPlanVersion.Status.ACTIVE:
        raise ValidationError({
            "pm_plan_version": (
                "فقط نسخه ACTIVE می‌تواند نوبت تعمیرات "
                "پیشگیرانه ایجاد کند."
            )
        })

    # 4. Prevent duplicate occurrence.
    if PMOccurrence.objects.filter(
        pm_plan_target=target,
        due_date=due_date,
    ).exists():
        raise ValidationError({
            "due_date": (
                "برای این هدف و این تاریخ، "
                "قبلاً یک نوبت PM ایجاد شده است."
            )
        })

    # 5. Inherit JobPlanRevision from the PM version.
    occurrence = PMOccurrence(
        pm_plan_target=target,
        job_plan_revision=version.job_plan_revision,
        due_date=due_date,
        status=PMOccurrence.Status.PLANNED,
    )

    # 6. Domain validation.
    occurrence.full_clean()

    # 7. Persist.
    occurrence.save()

    return occurrence    

@transaction.atomic
def create_pm_occurrence_work_order(
    *,
    occurrence,
    created_by,
):
    """
    Create and attach a preventive WorkOrder to a PLANNED PMOccurrence.

    The operation is atomic:
    either the WorkOrder and its tasks are created and the occurrence
    moves to WORK_ORDER_CREATED, or nothing is persisted.
    """

    # 1. Lock the occurrence.
    try:
        locked_occurrence = (
            PMOccurrence.objects
            .select_for_update()
            .select_related(
                "pm_plan_target",
                "pm_plan_target__pm_plan_version",
                "pm_plan_target__pm_plan_version__pm_plan",
                "job_plan_revision",
            )
            .get(pk=occurrence.pk)
        )
    except PMOccurrence.DoesNotExist:
        raise ValidationError({
            "occurrence": (
                "نوبت تعمیرات پیشگیرانه وجود ندارد."
            )
        })

    # 2. Only PLANNED occurrences can receive a WorkOrder.
    if locked_occurrence.status != PMOccurrence.Status.PLANNED:
        raise ValidationError({
            "status": (
                "فقط نوبت PLANNED می‌تواند "
                "دستور کار دریافت کند."
            )
        })

    # 3. Safety check: occurrence must not already have a WorkOrder.
    if locked_occurrence.work_order_id:
        raise ValidationError({
            "work_order": (
                "این نوبت از قبل دارای دستور کار است."
            )
        })

    # 4. Get target and PM plan.
    target = locked_occurrence.pm_plan_target
    version = target.pm_plan_version
    plan = version.pm_plan

    # 5. Create the WorkOrder based on the PM target.
    work_order = WorkOrder(
        site=plan.site,
        equipment=target.equipment,
        functional_location=(
            target.functional_location
            or target.matched_functional_location
        ),
        title=f"PM - {plan.name}",
        work_type=WorkOrder.WorkType.PREVENTIVE,
        created_by=created_by,
    )

    # 6. Validate WorkOrder domain rules.
    work_order.full_clean()

    # 7. Save WorkOrder.
    work_order.save()

    # 8. Create WorkOrderTasks from JobPlanTasks.
    job_plan_tasks = (
        locked_occurrence.job_plan_revision.tasks
        .all()
        .order_by("sequence", "created_at")
    )

    for job_plan_task in job_plan_tasks:
        WorkOrderTask.objects.create(
            work_order=work_order,
            sequence=job_plan_task.sequence,
            title=job_plan_task.title,
            description=job_plan_task.description,
            planned_duration_minutes=(
                job_plan_task.planned_duration_minutes
            ),
        )

    # 9. Attach WorkOrder to occurrence.
    locked_occurrence.work_order = work_order
    locked_occurrence.status = (
        PMOccurrence.Status.WORK_ORDER_CREATED
    )

    # 10. Validate occurrence domain rules.
    locked_occurrence.full_clean()

    # 11. Save occurrence.
    locked_occurrence.save(
        update_fields=[
            "work_order",
            "status",
            "updated_at",
        ]
    )

    return locked_occurrence, work_order       

@transaction.atomic
def complete_pm_occurrence(
    *,
    occurrence,
    completed_at=None,
    completion_note="",
):
    try:
        locked_occurrence = (
            PMOccurrence.objects
            .select_for_update()
            .select_related(
                "pm_plan_target",
                "pm_plan_target__pm_plan_version",
                "pm_plan_target__pm_plan_version__pm_plan",
                "pm_plan_target__pm_plan_version__job_plan_revision",
            )
            .get(pk=occurrence.pk)
        )
    except PMOccurrence.DoesNotExist:
        raise ValidationError({
            "occurrence": (
                "نوبت تعمیرات پیشگیرانه وجود ندارد."
            )
        })

    if locked_occurrence.status != PMOccurrence.Status.WORK_ORDER_CREATED:
        raise ValidationError({
            "status": (
                "فقط نوبتی که برای آن دستورکار ایجاد شده "
                "قابل تکمیل است."
            )
        })

    if locked_occurrence.work_order is None:
        raise ValidationError({
            "work_order": (
                "برای تکمیل نوبت، دستورکار باید وجود داشته باشد."
            )
        })

    if locked_occurrence.work_order.status != WorkOrder.Status.COMPLETED:
        raise ValidationError({
            "work_order": (
                "دستورکار باید ابتدا به وضعیت COMPLETED برسد."
            )
        })

    if completed_at is None:
        completed_at = timezone.now()

    target = (
        PMPlanTarget.objects
        .select_for_update()
        .select_related(
            "pm_plan_version",
            "pm_plan_version__pm_plan",
            "pm_plan_version__job_plan_revision",
        )
        .get(pk=locked_occurrence.pm_plan_target_id)
    )

    version = target.pm_plan_version

    if version.status != PMPlanVersion.Status.ACTIVE:
        raise ValidationError({
            "pm_plan_version": (
                "فقط نسخه ACTIVE می‌تواند تکمیل شود."
            )
        })

    if version.schedule_method == PMPlanVersion.ScheduleMethod.FIXED:
        next_due_date = _add_frequency(
            locked_occurrence.due_date,
            version.frequency_value,
            version.frequency_unit,
        )
    else:
        next_due_date = _add_frequency(
            completed_at.date(),
            version.frequency_value,
            version.frequency_unit,
        )

    locked_occurrence.status = PMOccurrence.Status.COMPLETED
    locked_occurrence.completed_at = completed_at
    locked_occurrence.completion_note = completion_note

    locked_occurrence.full_clean()
    locked_occurrence.save()

    target.last_completed_at = completed_at
    target.next_due_date = next_due_date

    target.full_clean()
    target.save(
        update_fields=[
            "last_completed_at",
            "next_due_date",
        ]
    )

    return locked_occurrence

@transaction.atomic
def generate_due_pm_occurrences(
    *,
    as_of_date,
    horizon_days=0,
):
    """
    Generate PM occurrences for active PM targets whose next_due_date
    is due within the requested horizon.

    The function is idempotent:
    an occurrence with the same target and due_date is never created twice.

    Returns:
        list[PMOccurrence]: occurrences created during this execution.
    """

    if not isinstance(as_of_date, date):
        raise ValidationError(
            "as_of_date باید از نوع date باشد."
        )

    if horizon_days < 0:
        raise ValidationError(
            "horizon_days نمی‌تواند منفی باشد."
        )

    cutoff_date = (
        as_of_date + timedelta(days=horizon_days)
    )

    targets = (
        PMPlanTarget.objects
        .select_related(
            "pm_plan_version",
            "pm_plan_version__pm_plan",
            "pm_plan_version__job_plan_revision",
        )
        .filter(
            is_active=True,
            next_due_date__lte=cutoff_date,
            pm_plan_version__status=PMPlanVersion.Status.ACTIVE,
            pm_plan_version__pm_plan__is_active=True,
        )
        .order_by(
            "next_due_date",
            "id",
        )
    )

    created_occurrences = []

    for target in targets:

        occurrence, created = PMOccurrence.objects.get_or_create(
            pm_plan_target=target,
            due_date=target.next_due_date,
            defaults={
                "job_plan_revision": (
                    target.pm_plan_version.job_plan_revision
                ),
                "status": PMOccurrence.Status.PLANNED,
            },
        )

        if created:
            created_occurrences.append(occurrence)

    return created_occurrences

def _add_months(base_date, months):
    total_months = (
        base_date.year * 12
        + (base_date.month - 1)
        + months
    )

    year = total_months // 12
    month = total_months % 12 + 1

    last_day = calendar.monthrange(year, month)[1]
    day = min(base_date.day, last_day)

    return base_date.replace(
        year=year,
        month=month,
        day=day,
    )


def _add_years(base_date, years):
    try:
        return base_date.replace(
            year=base_date.year + years
        )
    except ValueError:
        # February 29 -> February 28
        return base_date.replace(
            year=base_date.year + years,
            month=2,
            day=28,
        )


def _add_frequency(base_date, frequency_value, frequency_unit):
    if frequency_unit == PMPlanVersion.FrequencyUnit.DAY:
        return base_date + timedelta(days=frequency_value)

    if frequency_unit == PMPlanVersion.FrequencyUnit.WEEK:
        return base_date + timedelta(weeks=frequency_value)

    if frequency_unit == PMPlanVersion.FrequencyUnit.MONTH:
        return _add_months(
            base_date,
            frequency_value,
        )

    if frequency_unit == PMPlanVersion.FrequencyUnit.YEAR:
        return _add_years(
            base_date,
            frequency_value,
        )

    raise ValidationError({
        "frequency_unit": (
            "واحد تناوب برنامه تعمیرات پیشگیرانه معتبر نیست."
        )
    })

@transaction.atomic
def create_pm_plan_version(
    *,
    pm_plan,
    job_plan_revision,
    frequency_value,
    frequency_unit,
    start_date,
    equipment=None,
    functional_location=None,
    schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
    target_scope=PMPlanVersion.TargetScope.EXACT,
    lead_time_days=0,
    description="",
):
    """
    Create the next DRAFT version for an existing PMPlan.

    A PMPlan may have only one DRAFT version.
    The version number is generated automatically.
    """

    # 1. Lock and reload the PM Plan.
    try:
        locked_plan = (
            PMPlan.objects
            .select_for_update()
            .get(pk=pm_plan.pk)
        )
    except PMPlan.DoesNotExist:
        raise ValidationError({
            "pm_plan": "PM Plan انتخاب‌شده وجود ندارد."
        })

    # 2. A PM Plan may have only one DRAFT version.
    if locked_plan.versions.filter(
        status=PMPlanVersion.Status.DRAFT
    ).exists():
        raise ValidationError({
            "status": "این PM Plan در حال حاضر یک نسخه DRAFT دارد."
        })

    # 3. Calculate the next version number.
    last_version = (
        locked_plan.versions
        .order_by("-version_number")
        .first()
    )

    next_version_number = (
        last_version.version_number + 1
        if last_version
        else 1
    )

    # 4. Lock and reload the Job Plan Revision.
    try:
        locked_revision = (
            JobPlanRevision.objects
            .select_for_update()
            .select_related("job_plan")
            .get(pk=job_plan_revision.pk)
        )
    except JobPlanRevision.DoesNotExist:
        raise ValidationError({
            "job_plan_revision":
                "نسخه دستورالعمل انتخاب‌شده وجود ندارد."
        })

    # 5. Create the new version as DRAFT.
    version = PMPlanVersion(
        pm_plan=locked_plan,
        version_number=next_version_number,
        job_plan_revision=locked_revision,
        equipment=equipment,
        functional_location=functional_location,
        schedule_method=schedule_method,
        frequency_value=frequency_value,
        frequency_unit=frequency_unit,
        start_date=start_date,
        lead_time_days=lead_time_days,
        target_scope=target_scope,
        status=PMPlanVersion.Status.DRAFT,
        description=description,
    )

    # 6. Let the model enforce all business rules.
    version.full_clean()
    version.save()

    return version    

@transaction.atomic
def put_pm_plan_version_on_hold(
    *,
    pm_plan_version,
):
    """
    Put an ACTIVE PMPlanVersion on hold atomically.

    Rules:
    - Only ACTIVE versions can be put on hold.
    - The version configuration remains unchanged.
    - effective_from and activated_at are preserved.
    - effective_to remains None.
    """

    try:
        version = (
            PMPlanVersion.objects
            .select_for_update()
            .get(pk=pm_plan_version.pk)
        )
    except PMPlanVersion.DoesNotExist:
        raise ValidationError({
            "pm_plan_version": (
                "نسخه برنامه تعمیرات پیشگیرانه وجود ندارد."
            )
        })

    if version.status != PMPlanVersion.Status.ACTIVE:
        raise ValidationError({
            "status": (
                "فقط نسخه ACTIVE قابل انتقال به حالت ON_HOLD است."
            )
        })

    version.status = PMPlanVersion.Status.ON_HOLD

    version.full_clean()
    version.save(
        update_fields=[
            "status",
            "updated_at",
        ]
    )

    return version

@transaction.atomic
def resume_pm_plan_version(
    *,
    pm_plan_version,
):
    """
    Resume an ON_HOLD PMPlanVersion atomically.

    Rules:
    - Only ON_HOLD versions can be resumed.
    - The version becomes ACTIVE.
    - Any existing ACTIVE version of the same PMPlan is superseded.
    - The resumed version keeps its existing effective_from.
    - effective_to remains None.
    """

    try:
        version = (
            PMPlanVersion.objects
            .select_for_update()
            .get(pk=pm_plan_version.pk)
        )
    except PMPlanVersion.DoesNotExist:
        raise ValidationError({
            "pm_plan_version": (
                "نسخه برنامه تعمیرات پیشگیرانه وجود ندارد."
            )
        })

    if version.status != PMPlanVersion.Status.ON_HOLD:
        raise ValidationError({
            "status": (
                "فقط نسخه ON_HOLD قابل فعال‌سازی مجدد است."
            )
        })

    # Lock the PM Plan.
    pm_plan = (
        PMPlan.objects
        .select_for_update()
        .get(pk=version.pm_plan_id)
    )

    # Find and lock another ACTIVE version.
    current_active = (
        PMPlanVersion.objects
        .select_for_update()
        .filter(
            pm_plan=pm_plan,
            status=PMPlanVersion.Status.ACTIVE,
        )
        .exclude(pk=version.pk)
        .first()
    )

    # If another version is currently ACTIVE,
    # supersede it before resuming this version.
    if current_active is not None:
        effective_from = version.effective_from or timezone.localdate()

        if (
            current_active.effective_from
            and effective_from < current_active.effective_from
        ):
            raise ValidationError({
                "effective_from": (
                    "تاریخ فعال‌سازی نسخه ON_HOLD نمی‌تواند "
                    "قبل از تاریخ شروع نسخه فعال فعلی باشد."
                )
            })

        if effective_from == current_active.effective_from:
            previous_effective_to = effective_from
        else:
            previous_effective_to = (
                effective_from - timedelta(days=1)
            )

        current_active.status = PMPlanVersion.Status.SUPERSEDED
        current_active.effective_to = previous_effective_to

        current_active.full_clean()
        current_active.save(
            update_fields=[
                "status",
                "effective_to",
                "updated_at",
            ]
        )

    # Resume the ON_HOLD version.
    version.status = PMPlanVersion.Status.ACTIVE
    version.effective_to = None

    version.full_clean()
    version.save(
        update_fields=[
            "status",
            "effective_to",
            "updated_at",
        ]
    )

    return version    


def calculate_pm_schedule_status(
    *,
    start_date,
    frequency_value,
    frequency_unit,
    lead_time_days,
    reference_date,
):
    """
    Calculate the relevant PM occurrence and schedule status.

    Status rules:

        UPCOMING:
            reference_date < action_date

        DUE:
            action_date <= reference_date <= due_date

        OVERDUE:
            reference_date > due_date

    lead_time_days does not change the scheduled due date.
    It only determines the action date.
    """

    if frequency_value <= 0:
        raise ValueError(
            "frequency_value must be greater than zero."
        )

    if lead_time_days < 0:
        raise ValueError(
            "lead_time_days cannot be negative."
        )

    # ---------------------------------------------------------
    # Before first scheduled occurrence
    # ---------------------------------------------------------

    if reference_date < start_date:

        due_date = start_date

        action_date = (
            due_date
            - timedelta(days=lead_time_days)
        )

        if reference_date < action_date:
            status = "UPCOMING"
        else:
            status = "DUE"

        return {
            "status": status,
            "due_date": due_date,
            "action_date": action_date,
            "occurrence_number": 1,
        }

    # ---------------------------------------------------------
    # First/current occurrence
    # ---------------------------------------------------------

    occurrence_number = 1
    current_due_date = start_date

    while True:

        if frequency_unit == PMPlanVersion.FrequencyUnit.DAY:

            next_due_date = (
                current_due_date
                + timedelta(days=frequency_value)
            )

        elif frequency_unit == PMPlanVersion.FrequencyUnit.WEEK:

            next_due_date = (
                current_due_date
                + timedelta(weeks=frequency_value)
            )

        elif frequency_unit == PMPlanVersion.FrequencyUnit.MONTH:

            next_due_date = _add_months(
                current_due_date,
                frequency_value,
            )

        elif frequency_unit == PMPlanVersion.FrequencyUnit.YEAR:

            next_due_date = _add_months(
                current_due_date,
                frequency_value * 12,
            )

        else:

            raise ValueError(
                f"Unsupported frequency unit: {frequency_unit}"
            )

        # The next occurrence has not arrived yet.
        if reference_date < next_due_date:
            break

        current_due_date = next_due_date
        occurrence_number += 1

    # ---------------------------------------------------------
    # Calculate dates
    # ---------------------------------------------------------

    due_date = current_due_date

    action_date = (
        due_date
        - timedelta(days=lead_time_days)
    )

    # ---------------------------------------------------------
    # Calculate status
    # ---------------------------------------------------------

    if reference_date < action_date:

        status = "UPCOMING"

    elif reference_date <= due_date:

        status = "DUE"

    else:

        status = "OVERDUE"

    return {
        "status": status,
        "due_date": due_date,
        "action_date": action_date,
        "occurrence_number": occurrence_number,
    }


def calculate_pm_due_status(
    *,
    due_date,
    lead_time_days,
    reference_date,
):
    """
    Calculate the operational status of an existing PM due date.

    Status rules:

        UPCOMING:
            reference_date < action_date

        DUE:
            action_date <= reference_date <= due_date

        OVERDUE:
            reference_date > due_date

    lead_time_days does not change the due date.
    It only determines the action date.
    """

    if lead_time_days < 0:
        raise ValueError(
            "lead_time_days cannot be negative."
        )

    action_date = (
        due_date
        - timedelta(days=lead_time_days)
    )

    if reference_date < action_date:
        status = "UPCOMING"
    elif reference_date <= due_date:
        status = "DUE"
    else:
        status = "OVERDUE"

    return {
        "status": status,
        "due_date": due_date,
        "action_date": action_date,
    }
def get_active_pm_schedule_statuses(
    *,
    reference_date=None,
):
    """
    Return schedule status for all ACTIVE PM Plans.

    Schedule status is calculated from the active PM Plan Targets'
    next_due_date values.

    If a PM Plan has multiple active targets, the overall plan status
    is determined by priority:

        OVERDUE > DUE > UPCOMING

    Each result contains:
        - PM Plan
        - Version
        - Schedule status
        - Due date
        - Action date
        - Occurrence number
    """

    if reference_date is None:
        reference_date = timezone.localdate()

    active_versions = (
        PMPlanVersion.objects
        .filter(
            status=PMPlanVersion.Status.ACTIVE,
            pm_plan__is_active=True,
        )
        .select_related("pm_plan")
        .prefetch_related("targets")
        .order_by(
            "pm_plan__code",
            "version_number",
        )
    )

    results = []

    status_priority = {
        "UPCOMING": 1,
        "DUE": 2,
        "OVERDUE": 3,
    }

    for version in active_versions:

        active_targets = [
            target
            for target in version.targets.all()
            if target.is_active
        ]

        if not active_targets:
            continue

        target_schedules = []

        for target in active_targets:

            schedule = calculate_pm_due_status(
                due_date=target.next_due_date,
                lead_time_days=version.lead_time_days,
                reference_date=reference_date,
            )

            target_schedules.append(
                {
                    "target": target,
                    "status": schedule["status"],
                    "due_date": schedule["due_date"],
                    "action_date": schedule["action_date"],
                }
            )

        overall_schedule = max(
            target_schedules,
            key=lambda item: (
                status_priority[item["status"]],
                item["due_date"],
            ),
        )

        results.append(
            {
                "pm_plan": version.pm_plan,
                "version": version,
                "status": overall_schedule["status"],
                "due_date": overall_schedule["due_date"],
                "action_date": overall_schedule["action_date"],
                "occurrence_number": None,
            }
        )

    return results 