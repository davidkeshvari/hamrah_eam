
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from work_requests.models import WorkRequest
from work_requests.services import change_work_request_status

from .models import WorkOrder, WorkOrderStatusHistory


REQUEST_TYPE_MAPPING = {
    WorkRequest.RequestType.CORRECTIVE: WorkOrder.WorkType.CORRECTIVE,
    WorkRequest.RequestType.INSPECTION: WorkOrder.WorkType.INSPECTION,
    WorkRequest.RequestType.IMPROVEMENT: WorkOrder.WorkType.IMPROVEMENT,
    WorkRequest.RequestType.SAFETY: WorkOrder.WorkType.OTHER,
    WorkRequest.RequestType.OTHER: WorkOrder.WorkType.OTHER,
}


ALLOWED_WORK_ORDER_TRANSITIONS = {
    WorkOrder.Status.DRAFT: [
        WorkOrder.Status.PLANNED,
        WorkOrder.Status.CANCELLED,
    ],
    WorkOrder.Status.PLANNED: [
        WorkOrder.Status.RELEASED,
        WorkOrder.Status.DRAFT,
        WorkOrder.Status.CANCELLED,
    ],
    WorkOrder.Status.RELEASED: [
        WorkOrder.Status.IN_PROGRESS,
        WorkOrder.Status.ON_HOLD,
        WorkOrder.Status.CANCELLED,
    ],
    WorkOrder.Status.IN_PROGRESS: [
        WorkOrder.Status.ON_HOLD,
        WorkOrder.Status.COMPLETED,
    ],
    WorkOrder.Status.ON_HOLD: [
        WorkOrder.Status.IN_PROGRESS,
        WorkOrder.Status.CANCELLED,
    ],
    WorkOrder.Status.COMPLETED: [
        WorkOrder.Status.CLOSED,
    ],
    WorkOrder.Status.CLOSED: [],
    WorkOrder.Status.CANCELLED: [],
}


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
