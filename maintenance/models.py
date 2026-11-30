
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from work_orders.models import WorkOrder
from taxonomy.models import TaxonomyCode
from django.utils import timezone

class WorkOrderTask(models.Model):

    class Status(models.TextChoices):
        NOT_STARTED = "NOT_STARTED", "شروع‌نشده"
        IN_PROGRESS = "IN_PROGRESS", "در حال انجام"
        COMPLETED = "COMPLETED", "تکمیل‌شده"
        SKIPPED = "SKIPPED", "انجام‌نشده"
        PAUSED = "PAUSED", "متوقف موقت"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    work_order = models.ForeignKey(
        WorkOrder,
        on_delete=models.PROTECT,
        related_name="tasks",
    )

    sequence = models.PositiveSmallIntegerField(
        default=1,
        verbose_name="ترتیب فعالیت",
    )

    title = models.CharField(
        max_length=200,
        verbose_name="عنوان فعالیت",
    )

    description = models.TextField(
        blank=True,
        verbose_name="شرح فعالیت",
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.NOT_STARTED,
        verbose_name="وضعیت فعالیت",
    )

    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_work_order_tasks",
        verbose_name="تکنسین مسئول",
    )

    planned_duration_minutes = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name="مدت برنامه‌ریزی‌شده (دقیقه)",
    )

    actual_start = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="زمان شروع واقعی",
    )

    actual_end = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="زمان پایان واقعی",
    )

    completed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="completed_work_order_tasks",
        verbose_name="تکمیل‌کننده فعالیت",
    )

    completed_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="زمان تکمیل",
    )

    completion_note = models.TextField(
        blank=True,
        verbose_name="توضیحات نتیجه فعالیت",
    )

    @property
    def labor_cost(self):
        return sum(
            entry.total_cost
            for entry in self.labor_entries.all()
        )


    @property
    def material_cost(self):
        return sum(
            entry.total_cost
            for entry in self.material_entries.all()
        )


    @property
    def external_service_cost(self):
        return sum(
            entry.total_cost
            for entry in self.external_service_entries.all()
        )


    @property
    def total_cost(self):
        return (
            self.labor_cost
            + self.material_cost
            + self.external_service_cost
        )

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "work_order_tasks"

        ordering = ["sequence", "created_at"]

        verbose_name = "فعالیت دستور کار"
        verbose_name_plural = "فعالیت‌های دستور کار"

        permissions = [
            (
                "assign_workordertask",
                "Can assign work order task",
            ),
            (
                "start_workordertask",
                "Can start work order task",
            ),
            (
                "complete_workordertask",
                "Can complete work order task",
            ),
            (
                "skip_workordertask",
                "Can skip work order task",
            ),
            ("pause_workordertask", "Can pause work order task"),
            (
                "view_task_performance_report",
                "Can view task performance reports",
            ),
        ]

        constraints = [
            models.UniqueConstraint(
                fields=["work_order", "sequence"],
                name="uq_wo_task_sequence",
            ),
        ]

        indexes = [
            models.Index(
                fields=["work_order", "status"],
                name="ix_wot_workorder_status",
            ),
            models.Index(
                fields=["assigned_to", "status"],
                name="ix_wot_assigned_status",
            ),
        ]

    
    def clean(self):
        super().clean()

        errors = {}

        if (
            self.actual_start
            and self.actual_end
            and self.actual_end < self.actual_start
        ):
            errors["actual_end"] = (
                "زمان پایان واقعی نمی‌تواند "
                "قبل از زمان شروع باشد."
            )

        if self.status == self.Status.COMPLETED:
            if not self.actual_start:
                errors["actual_start"] = (
                    "برای فعالیت تکمیل‌شده، زمان شروع واقعی الزامی است."
                )

            if not self.actual_end:
                errors["actual_end"] = (
                    "برای فعالیت تکمیل‌شده، زمان پایان واقعی الزامی است."
                )

            if not self.completed_by:
                errors["completed_by"] = (
                    "برای فعالیت تکمیل‌شده، ثبت‌کننده تکمیل الزامی است."
                )

            if not self.completed_at:
                errors["completed_at"] = (
                    "برای فعالیت تکمیل‌شده، زمان تکمیل الزامی است."
                )

        if self.status == self.Status.SKIPPED:
            if self.completed_by:
                errors["completed_by"] = (
                    "فعالیت ردشده نباید ثبت‌کننده تکمیل داشته باشد."
                )

            if self.completed_at:
                errors["completed_at"] = (
                    "فعالیت ردشده نباید زمان تکمیل داشته باشد."
                )

        if errors:
            raise ValidationError(errors)


    def __str__(self):
        return (
            f"{self.work_order.work_order_number} - "
            f"{self.sequence} - {self.title}"
        )
    @property
    def total_work_duration_seconds(self):
        from django.utils import timezone

        now = timezone.now()

        total = 0

        for segment in self.time_segments.filter(
            segment_type="WORK"
        ):
            end_time = segment.ended_at or now

            total += (
                end_time - segment.started_at
            ).total_seconds()

        return int(total)


    @property
    def total_pause_duration_seconds(self):
        from django.utils import timezone

        now = timezone.now()

        total = 0

        for segment in self.time_segments.filter(
            segment_type="PAUSE"
        ):
            end_time = segment.ended_at or now

            total += (
                end_time - segment.started_at
            ).total_seconds()

        return int(total)
    @property
    def total_elapsed_duration_seconds(self):
        from django.utils import timezone

        segments = self.time_segments.all()

        first_segment = segments.order_by(
            "started_at"
        ).first()

        if first_segment is None:
            return 0

        last_segment = segments.order_by(
            "-started_at"
        ).first()

        end_time = last_segment.ended_at or timezone.now()

        return int(
            (end_time - first_segment.started_at).total_seconds()
        )

class WorkOrderTaskTimeSegment(models.Model):
    class PauseReason(models.TextChoices):
        WAITING_FOR_SPARE_PART = (
            "WAITING_FOR_SPARE_PART",
            "انتظار قطعه یدکی",
        )
        WAITING_FOR_PROCUREMENT = (
            "WAITING_FOR_PROCUREMENT",
            "انتظار خرید و تدارکات",
        )
        WAITING_FOR_PERMIT = (
            "WAITING_FOR_PERMIT",
            "انتظار مجوز کار",
        )
        WAITING_FOR_ISOLATION = (
            "WAITING_FOR_ISOLATION",
            "انتظار ایزولاسیون",
        )
        WAITING_FOR_EQUIPMENT = (
            "WAITING_FOR_EQUIPMENT",
            "انتظار آماده‌سازی تجهیز",
        )
        WAITING_FOR_APPROVAL = (
            "WAITING_FOR_APPROVAL",
            "انتظار تأیید",
        )
        OTHER = (
            "OTHER",
            "سایر موارد",
        )
    class SegmentType(models.TextChoices):
        WORK = "WORK", "کار"
        PAUSE = "PAUSE", "توقف"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    task = models.ForeignKey(
        WorkOrderTask,
        on_delete=models.PROTECT,
        related_name="time_segments",
    )

    segment_type = models.CharField(
        max_length=10,
        choices=SegmentType.choices,
    )

    started_at = models.DateTimeField()

    ended_at = models.DateTimeField(
        blank=True,
        null=True,
    )

    started_by = models.ForeignKey(
        "identity.User",
        on_delete=models.PROTECT,
        related_name="started_task_time_segments",
    )

    ended_by = models.ForeignKey(
        "identity.User",
        on_delete=models.PROTECT,
        related_name="ended_task_time_segments",
        blank=True,
        null=True,
    )

    reason_code = models.CharField(
    max_length=50,
    choices=PauseReason.choices,
    blank=True,
    default="",
)

    note = models.TextField(
        blank=True,
        default="",
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    class Meta:
        db_table = "work_order_task_time_segments"
        ordering = ["task", "started_at"]
        indexes = [
            models.Index(
                fields=["task", "started_at"],
            ),
            models.Index(
                fields=["task", "segment_type"],
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(ended_at__isnull=True)
                    | models.Q(ended_at__gte=models.F("started_at"))
                ),
                name="ck_task_time_segment_end_after_start",
            ),
            models.UniqueConstraint(
                fields=["task"],
                condition=models.Q(ended_at__isnull=True),
                name="uq_task_one_open_time_segment",
            ),
        ]

    def clean(self):
        super().clean()

        if (
            self.ended_at
            and self.ended_at < self.started_at
        ):
            raise ValidationError({
                "ended_at": (
                    "زمان پایان بازه نمی‌تواند "
                    "قبل از زمان شروع باشد."
                )
            })
        
        if (
            self.segment_type == self.SegmentType.PAUSE
            and not self.reason_code
        ):
            raise ValidationError({
                "reason_code": (
                    "برای بازه توقف، علت توقف الزامی است."
                )
            })

        if (
            self.segment_type == self.SegmentType.WORK
            and self.reason_code
        ):
            raise ValidationError({
                "reason_code": (
                    "برای بازه کاری، ثبت علت توقف مجاز نیست."
                )
            })    

    def __str__(self):
        return (
            f"{self.task} - "
            f"{self.get_segment_type_display()} - "
            f"{self.started_at}"
        )

class WorkOrderTaskStatusHistory(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    task = models.ForeignKey(
        WorkOrderTask,
        on_delete=models.PROTECT,
        related_name="status_history",
    )

    from_status = models.CharField(
        max_length=20,
        choices=WorkOrderTask.Status.choices,
    )

    to_status = models.CharField(
        max_length=20,
        choices=WorkOrderTask.Status.choices,
    )

    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="changed_work_order_task_statuses",
    )

    comment = models.TextField(
        blank=True,
        verbose_name="توضیحات تغییر وضعیت",
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "work_order_task_status_history"
        ordering = ["created_at"]
        verbose_name = "تاریخچه وضعیت فعالیت"
        verbose_name_plural = "تاریخچه وضعیت فعالیت‌ها"

        indexes = [
            models.Index(
                fields=["task", "created_at"],
                name="ix_wot_status_history",
            ),
        ]

    def __str__(self):
        return f"{self.task} - {self.from_status} -> {self.to_status}"


class WorkOrderTaskAssignmentHistory(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    task = models.ForeignKey(
        WorkOrderTask,
        on_delete=models.PROTECT,
        related_name="assignment_history",
    )

    previous_assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="previous_task_assignments",
    )

    new_assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="new_task_assignments",
    )

    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="performed_task_assignments",
    )

    comment = models.TextField(
        blank=True,
        verbose_name="توضیحات تخصیص",
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "work_order_task_assignment_history"
        ordering = ["created_at"]
        verbose_name = "تاریخچه تخصیص فعالیت"
        verbose_name_plural = "تاریخچه تخصیص فعالیت‌ها"

        indexes = [
            models.Index(
                fields=["task", "created_at"],
                name="ix_wot_assignment_history",
            ),
        ]

    def __str__(self):
        return f"{self.task} - {self.previous_assignee} -> {self.new_assignee}"

class WorkOrderTaskExecutionReport(models.Model):

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    task = models.ForeignKey(
        WorkOrderTask,
        on_delete=models.PROTECT,
        related_name="execution_reports",
    )

    report_number = models.CharField(
        max_length=50,
        unique=True,
    )
    class Status(models.TextChoices):
        SUBMITTED = "SUBMITTED", "ارسال‌شده"
        SUPERVISOR_RETURNED = "SUPERVISOR_RETURNED", "برگشت از سرپرست"
        SUPERVISOR_APPROVED = "SUPERVISOR_APPROVED", "تأیید سرپرست"
        FINAL_RETURNED = "FINAL_RETURNED", "برگشت از تأییدکننده نهایی"
        FINAL_APPROVED = "FINAL_APPROVED", "تأیید نهایی"

    submission_round = models.PositiveIntegerField(
        default=1,
        verbose_name="دور ارسال",
    )

    status = models.CharField(
        max_length=30,
        choices=Status.choices,
        default=Status.SUBMITTED,
        verbose_name="وضعیت گزارش",
    )

    submitted_at = models.DateTimeField(
        default=timezone.now,
        verbose_name="زمان ارسال",
    )

    supervisor_reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="reviewed_task_execution_reports_as_supervisor",
        verbose_name="بررسی‌کننده سرپرست",
    )

    supervisor_reviewed_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="زمان بررسی سرپرست",
    )

    supervisor_comment = models.TextField(
        blank=True,
        default="",
        verbose_name="نظر سرپرست",
    )

    final_reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="reviewed_task_execution_reports_as_final_approver",
        verbose_name="بررسی‌کننده نهایی",
    )

    final_reviewed_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="زمان بررسی نهایی",
    )

    final_comment = models.TextField(
        blank=True,
        default="",
        verbose_name="نظر تأییدکننده نهایی",
    )
    reported_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="submitted_task_execution_reports",
    )

    work_performed = models.TextField()

    findings = models.TextField(
        blank=True,
        default="",
    )

    failure_mode = models.ForeignKey(
        TaxonomyCode,
        on_delete=models.PROTECT,
        related_name="execution_failure_modes",
        null=True,
        blank=True,
        limit_choices_to={
            "taxonomy_type": TaxonomyCode.TaxonomyType.FAILURE_MODE,
        },
    )

    failure_mechanism = models.ForeignKey(
        TaxonomyCode,
        on_delete=models.PROTECT,
        related_name="execution_failure_mechanisms",
        null=True,
        blank=True,
        limit_choices_to={
            "taxonomy_type": TaxonomyCode.TaxonomyType.FAILURE_MECHANISM,
        },
    )

    failure_cause = models.ForeignKey(
        TaxonomyCode,
        on_delete=models.PROTECT,
        related_name="execution_failure_causes",
        null=True,
        blank=True,
        limit_choices_to={
            "taxonomy_type": TaxonomyCode.TaxonomyType.FAILURE_CAUSE,
        },
    )

    failure_effect = models.ForeignKey(
        TaxonomyCode,
        on_delete=models.PROTECT,
        related_name="execution_failure_effects",
        null=True,
        blank=True,
        limit_choices_to={
            "taxonomy_type": TaxonomyCode.TaxonomyType.FAILURE_EFFECT,
        },
    )

    maintenance_action = models.ForeignKey(
        TaxonomyCode,
        on_delete=models.PROTECT,
        related_name="execution_maintenance_actions",
        null=True,
        blank=True,
        limit_choices_to={
            "taxonomy_type": TaxonomyCode.TaxonomyType.FAILURE_ACTION,
        },
    )

    equipment_condition_after = models.CharField(
        max_length=30,
        blank=True,
        default="",
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    class Meta:
        db_table = "work_order_task_execution_reports"
        ordering = ["created_at"]
        indexes = [
            models.Index(
                fields=["task", "created_at"],
                name="ix_exec_report_task_created",
            ),
        ]
        permissions = [
            (
                "review_task_execution_report",
                "بررسی گزارش اجرای فعالیت",
            ),
            (
                "approve_task_execution_report",
                "تأیید گزارش اجرای فعالیت توسط سرپرست",
            ),
            (
                "final_approve_task_execution_report",
                "تأیید نهایی گزارش اجرای فعالیت",
            ),
        ]

    def clean(self):
        super().clean()

        errors = {}

        taxonomy_fields = {
            "failure_mode": TaxonomyCode.TaxonomyType.FAILURE_MODE,
            "failure_mechanism": TaxonomyCode.TaxonomyType.FAILURE_MECHANISM,
            "failure_cause": TaxonomyCode.TaxonomyType.FAILURE_CAUSE,
            "failure_effect": TaxonomyCode.TaxonomyType.FAILURE_EFFECT,
            "maintenance_action": TaxonomyCode.TaxonomyType.FAILURE_ACTION,
        }

        for field_name, expected_type in taxonomy_fields.items():
            taxonomy_code = getattr(self, field_name)

            if taxonomy_code and taxonomy_code.taxonomy_type != expected_type:
                errors[field_name] = (
                    "نوع کد طبقه‌بندی انتخاب‌شده با این فیلد مطابقت ندارد."
                )

        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return self.report_number

class WorkOrderTaskLaborEntry(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    task = models.ForeignKey(
        WorkOrderTask,
        on_delete=models.PROTECT,
        related_name="labor_entries",
    )

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="work_order_task_labor_entries",
    )

    start_time = models.DateTimeField(
        null=True,
        blank=True,
    )

    end_time = models.DateTimeField(
        null=True,
        blank=True,
    )

    hours = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        null=True,
        blank=True,
    )

    hourly_rate = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=0,
    )

    description = models.TextField(
        blank=True,
        default="",
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    class Meta:
        db_table = "work_order_task_labor_entries"
        ordering = ["created_at"]
        indexes = [
            models.Index(
                fields=["task", "created_at"],
                name="ix_labor_task_created",
            ),
            models.Index(
                fields=["user", "created_at"],
                name="ix_labor_user_created",
            ),
        ]

    def clean(self):
        super().clean()

        errors = {}

        if self.start_time and self.end_time:
            if self.end_time < self.start_time:
                errors["end_time"] = (
                    "زمان پایان نمی‌تواند قبل از زمان شروع باشد."
                )

        if self.hours is not None and self.hours < 0:
            errors["hours"] = (
                "ساعات کار نمی‌تواند منفی باشد."
            )

        if self.hourly_rate < 0:
            errors["hourly_rate"] = (
                "نرخ ساعتی نمی‌تواند منفی باشد."
            )

        if errors:
            raise ValidationError(errors)

    @property
    def total_cost(self):
        if self.hours is None:
            return 0

        return self.hours * self.hourly_rate

    def __str__(self):
        return (
            f"{self.task} - "
            f"{self.user} - "
            f"{self.hours or 0} h"
        )   

class WorkOrderTaskMaterialEntry(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    task = models.ForeignKey(
        WorkOrderTask,
        on_delete=models.PROTECT,
        related_name="material_entries",
    )

    material_code = models.CharField(
        max_length=100,
    )

    material_name = models.CharField(
        max_length=255,
    )

    quantity = models.DecimalField(
        max_digits=12,
        decimal_places=3,
    )

    unit = models.CharField(
        max_length=30,
    )

    unit_cost = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=0,
    )

    description = models.TextField(
        blank=True,
        default="",
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    class Meta:
        db_table = "work_order_task_material_entries"
        ordering = ["created_at"]
        indexes = [
            models.Index(
                fields=["task", "created_at"],
                name="ix_material_task_created",
            ),
            models.Index(
                fields=["material_code"],
                name="ix_material_code",
            ),
        ]

    def clean(self):
        super().clean()

        errors = {}

        if self.quantity <= 0:
            errors["quantity"] = (
                "مقدار مصرف باید بیشتر از صفر باشد."
            )

        if self.unit_cost < 0:
            errors["unit_cost"] = (
                "قیمت واحد نمی‌تواند منفی باشد."
            )

        if errors:
            raise ValidationError(errors)

    @property
    def total_cost(self):
        return self.quantity * self.unit_cost

    def __str__(self):
        return (
            f"{self.material_code} - "
            f"{self.material_name} - "
            f"{self.quantity} {self.unit}"
        )     

class WorkOrderTaskToolEntry(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    task = models.ForeignKey(
        WorkOrderTask,
        on_delete=models.PROTECT,
        related_name="tool_entries",
    )

    tool_code = models.CharField(
        max_length=100,
    )

    tool_name = models.CharField(
        max_length=255,
    )

    quantity = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=1,
    )

    unit = models.CharField(
        max_length=30,
        default="عدد",
    )

    description = models.TextField(
        blank=True,
        default="",
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    class Meta:
        db_table = "work_order_task_tool_entries"
        ordering = ["created_at"]
        indexes = [
            models.Index(
                fields=["task", "created_at"],
                name="ix_tool_task_created",
            ),
            models.Index(
                fields=["tool_code"],
                name="ix_tool_code",
            ),
        ]

    def clean(self):
        super().clean()

        errors = {}

        if self.quantity <= 0:
            errors["quantity"] = (
                "تعداد ابزار باید بیشتر از صفر باشد."
            )

        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return (
            f"{self.tool_code} - "
            f"{self.tool_name} - "
            f"{self.quantity} {self.unit}"
        )    


class WorkOrderTaskExternalServiceEntry(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    task = models.ForeignKey(
        WorkOrderTask,
        on_delete=models.PROTECT,
        related_name="external_service_entries",
    )

    service_provider = models.CharField(
        max_length=255,
    )

    service_description = models.TextField(
        blank=True,
        default="",
    )

    quantity = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=1,
    )

    unit = models.CharField(
        max_length=30,
        default="خدمت",
    )

    unit_cost = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=0,
    )

    reference_number = models.CharField(
        max_length=100,
        blank=True,
        default="",
    )

    description = models.TextField(
        blank=True,
        default="",
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    class Meta:
        db_table = "work_order_task_external_service_entries"
        ordering = ["created_at"]
        indexes = [
            models.Index(
                fields=["task", "created_at"],
                name="ix_extsvc_task_created",
            ),
            models.Index(
                fields=["service_provider"],
                name="ix_extsvc_provider",
            ),
        ]

    def clean(self):
        super().clean()

        errors = {}

        if self.quantity <= 0:
            errors["quantity"] = (
                "مقدار خدمت باید بیشتر از صفر باشد."
            )

        if self.unit_cost < 0:
            errors["unit_cost"] = (
                "هزینه واحد نمی‌تواند منفی باشد."
            )

        if errors:
            raise ValidationError(errors)

    @property
    def total_cost(self):
        return self.quantity * self.unit_cost

    def __str__(self):
        return (
            f"{self.service_provider} - "
            f"{self.service_description}"
        )


