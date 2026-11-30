
import uuid
from django.db.models import Q
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from django.utils import timezone
from django.db import transaction


class WorkOrderNumberSequence(models.Model):

    year = models.PositiveSmallIntegerField(unique=True)

    last_number = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "work_order_number_sequences"
        verbose_name = "شمارنده شماره دستور کار"
        verbose_name_plural = "شمارنده‌های شماره دستور کار"

    def __str__(self):
        return f"WO-{self.year}: {self.last_number}"

def generate_work_order_number():
    year = timezone.localdate().year

    with transaction.atomic():
        sequence, created = (
            WorkOrderNumberSequence.objects.get_or_create(
                year=year,
                defaults={"last_number": 0},
            )
        )

        sequence = (
            WorkOrderNumberSequence.objects
            .select_for_update()
            .get(pk=sequence.pk)
        )

        sequence.last_number += 1
        sequence.save(update_fields=["last_number"])

        return f"WO-{year}-{sequence.last_number:06d}"

class WorkOrder(models.Model):

    class WorkType(models.TextChoices):
        CORRECTIVE = "CORRECTIVE", "تعمیراتی"
        PREVENTIVE = "PREVENTIVE", "پیشگیرانه"
        INSPECTION = "INSPECTION", "بازرسی"
        IMPROVEMENT = "IMPROVEMENT", "بهبود"
        OTHER = "OTHER", "سایر"

    class Priority(models.TextChoices):
        LOW = "LOW", "کم"
        NORMAL = "NORMAL", "عادی"
        HIGH = "HIGH", "زیاد"
        URGENT = "URGENT", "فوری"

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "پیش‌نویس"
        PLANNED = "PLANNED", "برنامه‌ریزی‌شده"
        RELEASED = "RELEASED", "صادرشده"
        IN_PROGRESS = "IN_PROGRESS", "در حال انجام"
        ON_HOLD = "ON_HOLD", "متوقف موقت"
        COMPLETED = "COMPLETED", "تکمیل‌شده"
        CLOSED = "CLOSED", "بسته‌شده"
        CANCELLED = "CANCELLED", "لغوشده"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    work_order_number = models.CharField(
        max_length=20,
        unique=True,
        editable=False,
    )

    source_request = models.OneToOneField(
        "work_requests.WorkRequest",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="work_order",
    )

    site = models.ForeignKey(
        "organization.Site",
        on_delete=models.PROTECT,
        related_name="work_orders",
    )
        # مسئولیت‌های سازمانی دستورکار

    execution_department = models.ForeignKey(
        "organization.Department",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="execution_work_orders",
        verbose_name="واحد مجری",
    )

    maintenance_supervisor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="supervised_work_orders",
        verbose_name="سرپرست تعمیرات",
    )

    final_approver = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="final_approval_work_orders",
        verbose_name="تأییدکننده نهایی",
    )

    equipment = models.ForeignKey(
        "assets.Equipment",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="work_orders",
    )

    functional_location = models.ForeignKey(
        "assets.FunctionalLocation",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="work_orders",
    )

    title = models.CharField(max_length=200)

    description = models.TextField(blank=True)

    work_type = models.CharField(
        max_length=20,
        choices=WorkType.choices,
        default=WorkType.CORRECTIVE,
    )

    priority = models.CharField(
        max_length=10,
        choices=Priority.choices,
        default=Priority.NORMAL,
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
    )

    planned_start = models.DateTimeField(
        null=True,
        blank=True,
    )

    planned_end = models.DateTimeField(
        null=True,
        blank=True,
    )

    actual_start = models.DateTimeField(
        null=True,
        blank=True,
    )

    actual_end = models.DateTimeField(
        null=True,
        blank=True,
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_work_orders",
    )

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "work_orders"
        ordering = ["-created_at"]

        verbose_name = "دستور کار"
        verbose_name_plural = "دستورهای کار"

        indexes = [
            models.Index(
                fields=["site", "status"],
                name="ix_wo_site_status",
            ),
            models.Index(
                fields=["equipment", "status"],
                name="ix_wo_equip_status",
            ),
            models.Index(
                fields=["priority", "status"],
                name="ix_wo_priority_status",
            ),
            models.Index(
                fields=["planned_start"],
                name="ix_wo_planned_start",
            ),
        ]
        permissions = [
            (
                "release_workorder",
                "صدور دستورکار",
            ),
            (
                "start_workorder",
                "شروع اجرای دستورکار",
            ),
            (
                "complete_workorder",
                "تکمیل دستورکار",
            ),
            (
                "close_workorder",
                "بستن دستورکار",
            ),
            (
                "cancel_workorder",
                "لغو دستورکار",
            ),
        ]

    
    def clean(self):
        super().clean()
        errors = {}

        if (
            self.equipment
            and self.equipment.site_id != self.site_id
        ):
            errors["equipment"] = (
                "تجهیز انتخاب‌شده متعلق به سایت دستور کار نیست."
            )

        if (
            self.functional_location
            and self.functional_location.site_id != self.site_id
        ):
            errors["functional_location"] = (
                "موقعیت عملیاتی متعلق به سایت دستور کار نیست."
            )

        if (
            self.planned_start
            and self.planned_end
            and self.planned_end < self.planned_start
        ):
            errors["planned_end"] = (
                "زمان پایان برنامه‌ریزی‌شده نمی‌تواند "
                "قبل از زمان شروع باشد."
            )

        if (
            self.actual_start
            and self.actual_end
            and self.actual_end < self.actual_start
        ):
            errors["actual_end"] = (
                "زمان پایان واقعی نمی‌تواند قبل از زمان شروع باشد."
            )

        if (
            self.source_request
            and self.source_request.site_id != self.site_id
        ):
            errors["source_request"] = (
                "سایت درخواست مبدأ با سایت دستور کار یکسان نیست."
            )

        # کنترل یکسان بودن تجهیز با درخواست مبدأ
        if (
            self.source_request
            and self.source_request.equipment_id != self.equipment_id
        ):
            errors["equipment"] = (
                "تجهیز دستور کار باید با تجهیز درخواست مبدأ یکسان باشد."
            )

        # کنترل یکسان بودن موقعیت فنی با درخواست مبدأ
        if (
            self.source_request
            and self.source_request.functional_location_id
            != self.functional_location_id
        ):
            errors["functional_location"] = (
                "موقعیت فنی دستور کار باید با موقعیت فنی درخواست مبدأ یکسان باشد."
            )
                # کنترل واحد مجری
        if self.execution_department:
            department = self.execution_department

            if department.site_id != self.site_id:
                errors["execution_department"] = (
                    "واحد مجری باید متعلق به سایت دستورکار باشد."
                )

            elif not department.is_active:
                errors["execution_department"] = (
                    "واحد مجری غیرفعال است."
                )

            elif not department.site.is_active:
                errors["execution_department"] = (
                    "سایت واحد مجری غیرفعال است."
                )

        # کنترل سرپرست تعمیرات
        if self.maintenance_supervisor:
            if not self.execution_department_id:
                errors["maintenance_supervisor"] = (
                    "ابتدا واحد مجری را مشخص کنید."
                )

            else:
                from identity.models import UserDepartmentAssignment

                now = timezone.now()

                supervisor_assignment = (
                    UserDepartmentAssignment.objects.filter(
                        user_id=self.maintenance_supervisor_id,
                        department_id=self.execution_department_id,
                        role="SUPERVISOR",
                        is_active=True,
                        valid_from__lte=now,
                    )
                    .filter(
                        Q(valid_until__isnull=True)
                        | Q(valid_until__gte=now)
                    )
                    .exists()
                )

                if not supervisor_assignment:
                    errors["maintenance_supervisor"] = (
                        "سرپرست انتخاب‌شده باید عضو فعال "
                        "واحد مجری با نقش سرپرست باشد."
                    )

        # کنترل تأییدکننده نهایی
        # کنترل تأییدکننده نهایی
        if self.final_approver:
            from identity.models import UserDepartmentAssignment

            now = timezone.now()

            approver_assignment = (
                UserDepartmentAssignment.objects.filter(
                    user_id=self.final_approver_id,
                    department__site_id=self.site_id,
                    department__is_active=True,
                    department__site__is_active=True,
                    role__in=["MANAGER", "SUPERVISOR"],
                    is_active=True,
                    valid_from__lte=now,
                )
                .filter(
                    Q(valid_until__isnull=True)
                    | Q(valid_until__gte=now)
                )
                .exists()
            )

            if not approver_assignment:
                errors["final_approver"] = (
                    "تأییدکننده نهایی باید عضو فعال یکی از "
                    "واحدهای همان سایت با نقش مدیر یا سرپرست باشد."
                )
        if errors:
            raise ValidationError(errors)


    def __str__(self):
        return f"{self.work_order_number} - {self.title}"
        
    def save(self, *args, **kwargs):
        if not self.work_order_number:
            with transaction.atomic():
                self.work_order_number = generate_work_order_number()

                update_fields = kwargs.get("update_fields")

                if update_fields is not None:
                    kwargs["update_fields"] = (
                        set(update_fields) | {"work_order_number"}
                    )

                super().save(*args, **kwargs)
        else:
            super().save(*args, **kwargs)


class WorkOrderStatusHistory(models.Model):

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    work_order = models.ForeignKey(
        WorkOrder,
        on_delete=models.PROTECT,
        related_name="status_history",
    )

    from_status = models.CharField(
        max_length=20,
        choices=WorkOrder.Status.choices,
        blank=True,
    )

    to_status = models.CharField(
        max_length=20,
        choices=WorkOrder.Status.choices,
    )

    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="work_order_status_changes",
    )

    comment = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "work_order_status_history"
        ordering = ["created_at"]

        verbose_name = "تاریخچه وضعیت دستور کار"
        verbose_name_plural = "تاریخچه وضعیت دستورهای کار"

        indexes = [
            models.Index(
                fields=["work_order", "created_at"],
                name="ix_wo_history_date",
            ),
            models.Index(
                fields=["to_status", "created_at"],
                name="ix_wo_hist_status_date",
            ),
        ]

    def __str__(self):
        return (
            f"{self.work_order.work_order_number}: "
            f"{self.from_status or 'INITIAL'} -> {self.to_status}"
        )

class WorkOrderResponsibilityHistory(models.Model):

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    work_order = models.ForeignKey(
        WorkOrder,
        on_delete=models.PROTECT,
        related_name="responsibility_history",
    )

    previous_execution_department = models.ForeignKey(
        "organization.Department",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )

    new_execution_department = models.ForeignKey(
        "organization.Department",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )

    previous_maintenance_supervisor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )

    new_maintenance_supervisor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )

    previous_final_approver = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )

    new_final_approver = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )

    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="work_order_responsibility_changes",
    )

    comment = models.TextField(
        blank=True,
        verbose_name="علت تغییر",
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    class Meta:
        db_table = "work_order_responsibility_history"

        ordering = ["created_at"]

        verbose_name = "تاریخچه مسئولیت دستورکار"
        verbose_name_plural = "تاریخچه مسئولیت‌های دستورکار"

        indexes = [
            models.Index(
                fields=["work_order", "created_at"],
                name="ix_wo_resp_history_date",
            ),
        ]

    def __str__(self):
        return (
            f"{self.work_order.work_order_number} - "
            f"تغییر مسئولیت در {self.created_at}"
        )