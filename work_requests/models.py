
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone

def generate_work_request_number():
    year = timezone.localdate().year

    with transaction.atomic():
        sequence, created = WorkRequestNumberSequence.objects.get_or_create(
            year=year,
            defaults={"last_number": 0},
        )

        sequence = (
            WorkRequestNumberSequence.objects
            .select_for_update()
            .get(pk=sequence.pk)
        )

        sequence.last_number += 1
        sequence.save(update_fields=["last_number"])

        return f"WR-{year}-{sequence.last_number:06d}"
class WorkRequest(models.Model):

    class RequestType(models.TextChoices):
        CORRECTIVE = "CORRECTIVE", "تعمیراتی"
        INSPECTION = "INSPECTION", "بازرسی"
        IMPROVEMENT = "IMPROVEMENT", "بهبود"
        SAFETY = "SAFETY", "ایمنی"
        OTHER = "OTHER", "سایر"

    class Priority(models.TextChoices):
        LOW = "LOW", "کم"
        NORMAL = "NORMAL", "عادی"
        HIGH = "HIGH", "زیاد"
        URGENT = "URGENT", "فوری"

    class Status(models.TextChoices):
        NEW = "NEW", "جدید"
        UNDER_REVIEW = "UNDER_REVIEW", "در حال بررسی"
        APPROVED = "APPROVED", "تأیید شده"
        REJECTED = "REJECTED", "رد شده"
        RETURNED = "RETURNED", "بازگشت برای اصلاح"
        CONVERTED = "CONVERTED", "تبدیل به دستور کار"
        CANCELLED = "CANCELLED", "لغو شده"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    request_number = models.CharField(
    max_length=20,
    unique=True,
    editable=False,
    )
    site = models.ForeignKey(
        "organization.Site",
        on_delete=models.PROTECT,
        related_name="work_requests",
    )

    equipment = models.ForeignKey(
        "assets.Equipment",
        on_delete=models.PROTECT,
        related_name="work_requests",
        null=True,
        blank=True,
    )

    functional_location = models.ForeignKey(
        "assets.FunctionalLocation",
        on_delete=models.PROTECT,
        related_name="work_requests",
        null=True,
        blank=True,
    )

    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="submitted_work_requests",
    )

    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="reviewed_work_requests",
        null=True,
        blank=True,
    )

    title = models.CharField(max_length=200)

    description = models.TextField()

    request_type = models.CharField(
        max_length=20,
        choices=RequestType.choices,
        default=RequestType.CORRECTIVE,
    )

    priority = models.CharField(
        max_length=10,
        choices=Priority.choices,
        default=Priority.NORMAL,
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.NEW,
    )

    needed_by = models.DateField(
        null=True,
        blank=True,
    )

    review_comment = models.TextField(blank=True)

    rejection_reason = models.TextField(blank=True)

    requested_at = models.DateTimeField(auto_now_add=True)

    reviewed_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "work_requests"
        ordering = ["-created_at"]

        verbose_name = "درخواست کار"
        verbose_name_plural = "درخواست‌های کار"
        permissions = [
               
            (
                "review_workrequest",
                "Can review work request",
            ),
            (
                "self_approve_workrequest",
                "Can self approve work request",
            ),
            (
                "approve_workrequest",
                "Can approve work request",
            ),
            (
                "return_workrequest",
                "Can return work request",
            ),
            (
                "reject_workrequest",
                "Can reject work request",
            ),
            (
                "convert_workrequest",
                "Can convert work request",
            ),

        ]
        indexes = [
            models.Index(
                fields=["site", "status"],
                name="ix_wr_site_status",
            ),
            models.Index(
                fields=["equipment", "status"],
                name="ix_wr_equip_status",
            ),
            models.Index(
                fields=["requested_at"],
                name="ix_wr_requested_at",
            ),
            models.Index(
                fields=["priority", "status"],
                name="ix_wr_priority_status",
            ),
        ]
    def save(self, *args, **kwargs):
        if not self.request_number:
            with transaction.atomic():
                self.request_number = generate_work_request_number()

                update_fields = kwargs.get("update_fields")

                if update_fields is not None:
                    kwargs["update_fields"] = set(update_fields) | {
                        "request_number"
                    }

                super().save(*args, **kwargs)
        else:
            super().save(*args, **kwargs)
    def clean(self):
        super().clean()

        errors = {}

        if (
            self.equipment_id
            and self.site_id
            and self.equipment.site_id != self.site_id
        ):
            errors["equipment"] = (
                "تجهیز باید متعلق به سایت انتخاب‌شده باشد."
            )

        if (
            self.functional_location_id
            and self.site_id
            and self.functional_location.site_id != self.site_id
        ):
            errors["functional_location"] = (
                "موقعیت عملیاتی باید متعلق به سایت انتخاب‌شده باشد."
            )

        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return self.title

class WorkRequestStatusHistory(models.Model):

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    work_request = models.ForeignKey(
        WorkRequest,
        on_delete=models.PROTECT,
        related_name="status_history",
    )

    from_status = models.CharField(
        max_length=20,
        choices=WorkRequest.Status.choices,
        blank=True,
    )

    to_status = models.CharField(
        max_length=20,
        choices=WorkRequest.Status.choices,
    )

    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="work_request_status_changes",
    )

    comment = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "work_request_status_history"

        ordering = ["created_at"]

        verbose_name = "تاریخچه وضعیت درخواست کار"
        verbose_name_plural = "تاریخچه وضعیت درخواست‌های کار"

        indexes = [
            models.Index(
                fields=["work_request", "created_at"],
                name="ix_wr_history_request",
            ),
            models.Index(
                fields=["to_status", "created_at"],
                name="ix_wr_history_status",
            ),
        ]

    def __str__(self):
        return (
            f"{self.work_request.title}: "
            f"{self.from_status or 'شروع'} -> {self.to_status}"
        )
class WorkRequestNumberSequence(models.Model):

    year = models.PositiveSmallIntegerField(
        unique=True,
    )

    last_number = models.PositiveIntegerField(
        default=0,
    )

    class Meta:
        db_table = "work_request_number_sequences"

        verbose_name = "شمارنده شماره درخواست کار"
        verbose_name_plural = "شمارنده‌های شماره درخواست کار"

    def __str__(self):
        return f"WR-{self.year}: {self.last_number}"