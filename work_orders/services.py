from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from identity.models import UserDepartmentAssignment
from work_requests.models import WorkRequest
from work_requests.services import change_work_request_status

from .models import (
    WorkOrder,
    WorkOrderStatusHistory,
    WorkOrderResponsibilityHistory,
)
from .rules import WORK_ORDER_TRANSITIONS

REQUEST_TYPE_MAPPING = {
    WorkRequest.RequestType.CORRECTIVE: WorkOrder.WorkType.CORRECTIVE,
    WorkRequest.RequestType.INSPECTION: WorkOrder.WorkType.INSPECTION,
    WorkRequest.RequestType.IMPROVEMENT: WorkOrder.WorkType.IMPROVEMENT,
    WorkRequest.RequestType.SAFETY: WorkOrder.WorkType.OTHER,
    WorkRequest.RequestType.OTHER: WorkOrder.WorkType.OTHER,
}


ALLOWED_WORK_ORDER_TRANSITIONS = WORK_ORDER_TRANSITIONS


@transaction.atomic
def create_work_order(
    *,
    created_by,
    _allow_source_request=False,
    **work_order_data
    ):
    if created_by is None:
        raise ValidationError(
            "کاربر ایجادکننده دستور کار مشخص نشده است."
        )

    requested_status = work_order_data.pop(
        "status",
        WorkOrder.Status.DRAFT,
    )
    if (
    work_order_data.get("source_request") is not None
    and not _allow_source_request
    ):
        raise ValidationError(
            "ایجاد دستور کار از درخواست مبدأ فقط از مسیر تبدیل درخواست امکان‌پذیر است."
        )
    if requested_status != WorkOrder.Status.DRAFT:
        raise ValidationError(
            "دستور کار جدید باید با وضعیت DRAFT ایجاد شود."
        )

    work_order = WorkOrder(
        created_by=created_by,
        status=WorkOrder.Status.DRAFT,
        **work_order_data,
    )

    work_order.full_clean(exclude=["work_order_number"])
    work_order.save()

    WorkOrderStatusHistory.objects.create(
        work_order=work_order,
        from_status="",
        to_status=WorkOrder.Status.DRAFT,
        changed_by=created_by,
        comment="ایجاد اولیه دستور کار",
    )

    return work_order


@transaction.atomic
def convert_work_request_to_work_order(*, request_id, actor):
    if actor is None:
        raise ValidationError(
            "کاربر ایجادکننده دستور کار مشخص نشده است."
        )

    try:
        work_request = (
            WorkRequest.objects
            .select_for_update(of=("self",))
            .select_related("site", "equipment", "functional_location")
            .get(pk=request_id)
        )
    except WorkRequest.DoesNotExist:
        raise ValidationError("درخواست کار موردنظر پیدا نشد.")

    if work_request.status != WorkRequest.Status.APPROVED:
        raise ValidationError(
            "فقط درخواست تأییدشده قابل تبدیل به دستور کار است."
        )

    if WorkOrder.objects.filter(source_request=work_request).exists():
        raise ValidationError(
            "برای این درخواست قبلاً دستور کار ایجاد شده است."
        )

    work_order = create_work_order(
        created_by=actor,
        _allow_source_request=True,
        source_request=work_request,
        site=work_request.site,
        equipment=work_request.equipment,
        functional_location=work_request.functional_location,
        title=work_request.title,
        description=work_request.description,
        work_type=REQUEST_TYPE_MAPPING[work_request.request_type],
        priority=work_request.priority,
    )

    change_work_request_status(
        request_id=work_request.id,
        new_status=WorkRequest.Status.CONVERTED,
        actor=actor,
        comment=f"تبدیل به دستور کار {work_order.work_order_number}",
    )

    return work_order


@transaction.atomic
def change_work_order_status(
    work_order_id,
    new_status,
    actor=None,
    comment="",
    ):
    if actor is None:
        raise ValidationError(
            "کاربر تغییر‌دهنده وضعیت دستور کار مشخص نشده است."
        )

    try:
        work_order = (
            WorkOrder.objects
            .select_for_update()
            .get(pk=work_order_id)
        )
    except WorkOrder.DoesNotExist:
        raise ValidationError(
            "دستور کار موردنظر پیدا نشد."
        )

    if new_status not in WorkOrder.Status.values:
        raise ValidationError("وضعیت جدید معتبر نیست.")

    old_status = work_order.status

    if new_status not in ALLOWED_WORK_ORDER_TRANSITIONS.get(
        old_status, []
    ):
        raise ValidationError(
            f"تغییر وضعیت از {old_status} به {new_status} مجاز نیست."
        )

    now = timezone.now()

    if new_status == WorkOrder.Status.IN_PROGRESS:
        if work_order.actual_start is None:
            work_order.actual_start = now

    if new_status == WorkOrder.Status.COMPLETED:
        if work_order.actual_start is None:
            raise ValidationError(
                "بدون ثبت زمان شروع واقعی، تکمیل دستور کار مجاز نیست."
            )

        if work_order.actual_end is None:
            work_order.actual_end = now

    work_order.status = new_status

    work_order.save(
        update_fields=[
            "status",
            "actual_start",
            "actual_end",
            "updated_at",
        ]
    )

    WorkOrderStatusHistory.objects.create(
        work_order=work_order,
        from_status=old_status,
        to_status=new_status,
        changed_by=actor,
        comment=comment,
    )

    return work_order


class WorkOrderResponsibilityService:

    @staticmethod
    def get_eligible_supervisors(department):
        """
        دریافت سرپرستان فعال و معتبر واحد انتخاب‌شده.
        """
        now = timezone.now()

        return (
            UserDepartmentAssignment.objects
            .filter(
                department=department,
                department__is_active=True,
                department__site__is_active=True,
                role=UserDepartmentAssignment.Role.SUPERVISOR,
                is_active=True,
                valid_from__lte=now,
            )
            .filter(
                Q(valid_until__isnull=True)
                | Q(valid_until__gte=now)
            )
            .select_related("user", "department")
            .order_by("user__username")
        )

    @staticmethod
    def get_eligible_final_approvers(site):
        """
        دریافت مدیران و سرپرستان فعال و معتبر در واحدهای همان سایت.
        """
        now = timezone.now()

        return (
            UserDepartmentAssignment.objects
            .filter(
                department__site=site,
                department__is_active=True,
                department__site__is_active=True,
                role__in=[
                    UserDepartmentAssignment.Role.MANAGER,
                    UserDepartmentAssignment.Role.SUPERVISOR,
                ],
                is_active=True,
                valid_from__lte=now,
            )
            .filter(
                Q(valid_until__isnull=True)
                | Q(valid_until__gte=now)
            )
            .select_related("user", "department")
            .order_by("user__username", "department__code")
        )

    @staticmethod
    def validate_responsibilities(
        work_order,
        *,
        execution_department=None,
        maintenance_supervisor=None,
        final_approver=None,
    ):
        errors = {}
        site = work_order.site

        # بررسی واحد مجری
        if execution_department is not None:

            if execution_department.site_id != site.id:
                errors["execution_department"] = (
                    "واحد مجری باید متعلق به سایت دستورکار باشد."
                )

            elif not execution_department.is_active:
                errors["execution_department"] = (
                    "واحد مجری غیرفعال است."
                )

            elif not execution_department.site.is_active:
                errors["execution_department"] = (
                    "سایت واحد مجری غیرفعال است."
                )

        # بررسی سرپرست تعمیرات
        if maintenance_supervisor is not None:

            if execution_department is None:
                errors["maintenance_supervisor"] = (
                    "برای تعیین سرپرست تعمیرات، ابتدا واحد مجری را مشخص کنید."
                )

            else:
                eligible = (
                    WorkOrderResponsibilityService
                    .get_eligible_supervisors(execution_department)
                    .filter(user_id=maintenance_supervisor.pk)
                    .exists()
                )

                if not eligible:
                    errors["maintenance_supervisor"] = (
                        "سرپرست انتخاب‌شده عضو فعال و معتبر واحد مجری نیست."
                    )

        # بررسی تأییدکننده نهایی
        if final_approver is not None:

            eligible = (
                WorkOrderResponsibilityService
                .get_eligible_final_approvers(site)
                .filter(user_id=final_approver.pk)
                .exists()
            )

            if not eligible:
                errors["final_approver"] = (
                    "تأییدکننده نهایی باید عضو فعال و معتبر یکی از "
                    "واحدهای همان سایت با نقش مدیر یا سرپرست باشد."
                )

        if errors:
            raise ValidationError(errors)

    @staticmethod
    @transaction.atomic
    def assign_responsibilities(
        work_order,
        user,
        *,
        execution_department,
        maintenance_supervisor=None,
        final_approver=None,
        comment="",
    ):
        """
        تعیین یا تغییر مسئولیت‌های دستورکار و ثبت تاریخچه تغییرات.
        """

        if user is None:
            raise ValidationError(
                "کاربر تغییر‌دهنده مسئولیت‌های دستورکار مشخص نشده است."
            )

        if execution_department is None:
            raise ValidationError({
                "execution_department": "واحد مجری الزامی است."
            })

        # دریافت سرپرستان واجد شرایط
        supervisors = list(
            WorkOrderResponsibilityService
            .get_eligible_supervisors(execution_department)
        )

        # انتخاب خودکار فقط در صورت وجود دقیقاً یک سرپرست
        if maintenance_supervisor is None:

            if len(supervisors) == 1:
                maintenance_supervisor = supervisors[0].user

            elif len(supervisors) == 0:
                raise ValidationError({
                    "maintenance_supervisor": (
                        "برای واحد مجری انتخاب‌شده هیچ سرپرست فعال "
                        "و معتبری وجود ندارد."
                    )
                })

            else:
                raise ValidationError({
                    "maintenance_supervisor": (
                        "برای واحد مجری چند سرپرست فعال وجود دارد؛ "
                        "انتخاب سرپرست الزامی است."
                    )
                })

        # اعتبارسنجی مسئولیت‌ها
        WorkOrderResponsibilityService.validate_responsibilities(
            work_order,
            execution_department=execution_department,
            maintenance_supervisor=maintenance_supervisor,
            final_approver=final_approver,
        )

        # مقادیر قبلی
        previous_execution_department = (
            work_order.execution_department
        )

        previous_maintenance_supervisor = (
            work_order.maintenance_supervisor
        )

        previous_final_approver = (
            work_order.final_approver
        )

        # بررسی اینکه آیا تغییری اتفاق افتاده است
        has_changed = (
            previous_execution_department != execution_department
            or previous_maintenance_supervisor != maintenance_supervisor
            or previous_final_approver != final_approver
        )

        if not has_changed:
            return work_order

        # ثبت مقادیر جدید
        work_order.execution_department = execution_department
        work_order.maintenance_supervisor = maintenance_supervisor
        work_order.final_approver = final_approver

        work_order.save(
            update_fields=[
                "execution_department",
                "maintenance_supervisor",
                "final_approver",
                "updated_at",
            ]
        )

        # ثبت تاریخچه
        WorkOrderResponsibilityHistory.objects.create(
            work_order=work_order,

            previous_execution_department=(
                previous_execution_department
            ),
            new_execution_department=execution_department,

            previous_maintenance_supervisor=(
                previous_maintenance_supervisor
            ),
            new_maintenance_supervisor=maintenance_supervisor,

            previous_final_approver=previous_final_approver,
            new_final_approver=final_approver,

            changed_by=user,
            comment=comment,
        )

        return work_order