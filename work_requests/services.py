
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import WorkRequest, WorkRequestStatusHistory


ALLOWED_TRANSITIONS = {
    WorkRequest.Status.NEW: [
        WorkRequest.Status.UNDER_REVIEW,
        WorkRequest.Status.CANCELLED,
    ],

    WorkRequest.Status.UNDER_REVIEW: [
        WorkRequest.Status.APPROVED,
        WorkRequest.Status.REJECTED,
        WorkRequest.Status.RETURNED,
    ],

    WorkRequest.Status.RETURNED: [
        WorkRequest.Status.UNDER_REVIEW,
        WorkRequest.Status.CANCELLED,
    ],

    WorkRequest.Status.APPROVED: [
        WorkRequest.Status.CONVERTED,
        WorkRequest.Status.CANCELLED,
    ],

    WorkRequest.Status.REJECTED: [],
    WorkRequest.Status.CONVERTED: [],
    WorkRequest.Status.CANCELLED: [],
}


@transaction.atomic
def create_work_request(*, requested_by, **request_data):
    """
    ایجاد درخواست کار جدید همراه با اعتبارسنجی
    و ثبت اولین تاریخچه وضعیت.
    """

    if (
        "status" in request_data
        and request_data["status"] != WorkRequest.Status.NEW
    ):
        raise ValidationError(
            "درخواست جدید باید با وضعیت NEW ثبت شود."
        )

    request_data.pop("status", None)

    work_request = WorkRequest(
        requested_by=requested_by,
        status=WorkRequest.Status.NEW,
        **request_data,
    )

    # اعتبارسنجی تمام فیلدها به‌جز شماره‌ای که خودکار تولید می‌شود.
    work_request.full_clean(exclude=["request_number"])

    # ذخیره درخواست
    work_request.save()

    # ثبت اولین رویداد تاریخچه
    WorkRequestStatusHistory.objects.create(
        work_request=work_request,
        from_status="",
        to_status=WorkRequest.Status.NEW,
        changed_by=requested_by,
        comment="ثبت اولیه درخواست",
    )

    return work_request


@transaction.atomic
def change_work_request_status(
    request_id,
    new_status,
    actor=None,
    comment="",
):
    """
    تغییر کنترل‌شده وضعیت درخواست کار همراه با ثبت تاریخچه.
    """

    try:
        work_request = (
            WorkRequest.objects
            .select_for_update()
            .get(pk=request_id)
        )
    except WorkRequest.DoesNotExist:
        raise ValidationError("درخواست کار موردنظر پیدا نشد.")

    old_status = work_request.status

    if new_status not in WorkRequest.Status.values:
        raise ValidationError("وضعیت جدید معتبر نیست.")

    if new_status not in ALLOWED_TRANSITIONS.get(old_status, []):
        raise ValidationError(
            f"تغییر وضعیت از {old_status} به {new_status} مجاز نیست."
        )

    if new_status in [
        WorkRequest.Status.APPROVED,
        WorkRequest.Status.REJECTED,
        WorkRequest.Status.RETURNED,
    ]:
        work_request.reviewed_by = actor
        work_request.reviewed_at = timezone.now()
        work_request.review_comment = comment

    if new_status == WorkRequest.Status.REJECTED:
        if not comment.strip():
            raise ValidationError(
                "برای رد درخواست، ثبت علت رد الزامی است."
            )

        work_request.rejection_reason = comment

    work_request.status = new_status

    work_request.save(
        update_fields=[
            "status",
            "reviewed_by",
            "reviewed_at",
            "review_comment",
            "rejection_reason",
            "updated_at",
        ]
    )

    WorkRequestStatusHistory.objects.create(
        work_request=work_request,
        from_status=old_status,
        to_status=new_status,
        changed_by=actor,
        comment=comment,
    )

    return work_request
