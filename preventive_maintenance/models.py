
import uuid
from django.conf import settings
from django.db import models
from django.utils import timezone
from django.core.exceptions import ValidationError

class JobPlan(models.Model):

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    site = models.ForeignKey(
        "organization.Site",
        on_delete=models.PROTECT,
        related_name="job_plans"
    )

    code = models.CharField(
        max_length=50
    )

    name = models.CharField(
        max_length=200
    )

    name_en = models.CharField(
        max_length=200,
        blank=True
    )

    description = models.TextField(
        blank=True
    )

    is_active = models.BooleanField(
        default=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        db_table = "job_plans"
        ordering = ["site", "code"]

        constraints = [
            models.UniqueConstraint(
                fields=["site", "code"],
                name="uq_job_plan_site_code"
            )
        ]

        verbose_name = "دستورالعمل تعمیراتی"
        verbose_name_plural = "دستورالعمل‌های تعمیراتی"

    def __str__(self):
        return f"{self.code} - {self.name}"


class JobPlanRevision(models.Model):

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "پیش‌نویس"
        APPROVED = "APPROVED", "تأیید شده"
        OBSOLETE = "OBSOLETE", "منسوخ شده"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    job_plan = models.ForeignKey(
        JobPlan,
        on_delete=models.PROTECT,
        related_name="revisions"
    )

    revision_number = models.PositiveIntegerField()

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT
    )

    effective_from = models.DateField(
        null=True,
        blank=True
    )

    effective_to = models.DateField(
        null=True,
        blank=True
    )

    created_by = models.ForeignKey(
    settings.AUTH_USER_MODEL,
    on_delete=models.PROTECT,
    related_name="created_job_plan_revisions"
)

    approved_by = models.ForeignKey(
    settings.AUTH_USER_MODEL,
    on_delete=models.PROTECT,
    related_name="approved_job_plan_revisions",
    null=True,
    blank=True
)

    approved_at = models.DateTimeField(
        null=True,
        blank=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        db_table = "job_plan_revisions"
        ordering = ["job_plan", "revision_number"]

        constraints = [
            models.UniqueConstraint(
                fields=["job_plan", "revision_number"],
                name="uq_job_plan_revision_number"
            )
        ]

        verbose_name = "نسخه دستورالعمل تعمیراتی"
        verbose_name_plural = "نسخه‌های دستورالعمل تعمیراتی"

    def clean(self):
        from django.core.exceptions import ValidationError

        errors = {}

        # کنترل ترتیب تاریخ اعتبار
        if (
            self.effective_from
            and self.effective_to
            and self.effective_to < self.effective_from
        ):
            errors["effective_to"] = (
                "تاریخ پایان اعتبار نمی‌تواند قبل از تاریخ شروع باشد."
            )

        # نسخه تأییدشده باید اطلاعات تأیید داشته باشد
        if self.status == self.Status.APPROVED:
            if not self.approved_by_id:
                errors["approved_by"] = (
                    "برای تأیید نسخه، ثبت تأییدکننده الزامی است."
                )

            if not self.approved_at:
                errors["approved_at"] = (
                    "برای تأیید نسخه، ثبت زمان تأیید الزامی است."
                )

        # نسخه پیش‌نویس نباید اطلاعات تأیید داشته باشد
        if self.status == self.Status.DRAFT:
            if self.approved_by_id or self.approved_at:
                errors["status"] = (
                    "نسخه پیش‌نویس نباید اطلاعات تأیید داشته باشد."
                )

        # جلوگیری از تغییر محتوای نسخه پس از تأیید یا منسوخ شدن
        if self.pk:
            old_revision = (
                JobPlanRevision.objects
                .filter(pk=self.pk)
                .first()
            )

            if old_revision and old_revision.status != self.Status.DRAFT:
                protected_fields = [
                    "job_plan_id",
                    "revision_number",
                    "effective_from",
                    "effective_to",
                ]

                for field in protected_fields:
                    if getattr(old_revision, field) != getattr(self, field):
                        errors[field.removesuffix("_id")] = (
                            "اطلاعات نسخه تأییدشده یا منسوخ‌شده قابل تغییر نیست."
                        )

                if old_revision.status == self.Status.APPROVED:
                    if self.status == self.Status.DRAFT:
                        errors["status"] = (
                            "بازگرداندن نسخه تأییدشده به پیش‌نویس مجاز نیست."
                        )

        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return (
            f"{self.job_plan.code} "
            f"- Revision {self.revision_number}"
        )


class JobPlanTask(models.Model):

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    revision = models.ForeignKey(
        JobPlanRevision,
        on_delete=models.PROTECT,
        related_name="tasks"
    )

    sequence = models.PositiveIntegerField()

    title = models.CharField(
        max_length=200
    )

    description = models.TextField(
        blank=True
    )

    planned_duration_minutes = models.PositiveIntegerField(
        default=0
    )

    is_mandatory = models.BooleanField(
        default=True
    )

    safety_notes = models.TextField(
        blank=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        db_table = "job_plan_tasks"

        ordering = [
            "revision",
            "sequence"
        ]

        constraints = [
            models.UniqueConstraint(
                fields=["revision", "sequence"],
                name="uq_job_plan_task_sequence"
            )
        ]

        verbose_name = "فعالیت دستورالعمل تعمیراتی"
        verbose_name_plural = "فعالیت‌های دستورالعمل تعمیراتی"

    def __str__(self):
        return (
            f"{self.revision} "
            f"- {self.sequence}. {self.title}"
        )

    def clean(self):
        from django.core.exceptions import ValidationError

        if not self.revision_id:
            return

        revision = self.revision

        if revision.status != JobPlanRevision.Status.DRAFT:
            raise ValidationError({
                "revision": (
                    "افزودن یا تغییر فعالیت فقط برای نسخه پیش‌نویس مجاز است."
                )
            })    


class PMPlan(models.Model):

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    site = models.ForeignKey(
        "organization.Site",
        on_delete=models.PROTECT,
        related_name="pm_plans"
    )

    code = models.CharField(
        max_length=50
    )

    name = models.CharField(
        max_length=200
    )

    name_en = models.CharField(
        max_length=200,
        blank=True
    )

    description = models.TextField(
        blank=True
    )

    is_active = models.BooleanField(
        default=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        db_table = "pm_plans"

        ordering = [
            "site",
            "code"
        ]

        constraints = [
            models.UniqueConstraint(
                fields=["site", "code"],
                name="uq_pm_plan_site_code"
            )
        ]

        verbose_name = "برنامه تعمیرات پیشگیرانه"
        verbose_name_plural = "برنامه‌های تعمیرات پیشگیرانه"

    def __str__(self):
        return f"{self.code} - {self.name}"



class PMPlanVersion(models.Model):

    class ScheduleMethod(models.TextChoices):
        FIXED = "FIXED", "ثابت"
        FLOATING = "FLOATING", "شناور"

    class FrequencyUnit(models.TextChoices):
        DAY = "DAY", "روز"
        WEEK = "WEEK", "هفته"
        MONTH = "MONTH", "ماه"
        YEAR = "YEAR", "سال"

    class TargetScope(models.TextChoices):
        EXACT = "EXACT", "فقط هدف انتخاب‌شده"
        DESCENDANT_EQUIPMENT = (
            "DESCENDANT_EQUIPMENT",
            "تجهیزات زیرمجموعه"
        )

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "پیش‌نویس"
        ACTIVE = "ACTIVE", "فعال"
        ON_HOLD = "ON_HOLD", "متوقف موقت"
        SUPERSEDED = "SUPERSEDED", "جایگزین‌شده"
        CLOSED = "CLOSED", "بسته‌شده"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    pm_plan = models.ForeignKey(
        PMPlan,
        on_delete=models.PROTECT,
        related_name="versions"
    )

    version_number = models.PositiveIntegerField()

    job_plan_revision = models.ForeignKey(
        JobPlanRevision,
        on_delete=models.PROTECT,
        related_name="pm_plan_versions"
    )

    equipment = models.ForeignKey(
        "assets.Equipment",
        on_delete=models.PROTECT,
        related_name="pm_plan_versions",
        null=True,
        blank=True
    )

    functional_location = models.ForeignKey(
        "assets.FunctionalLocation",
        on_delete=models.PROTECT,
        related_name="pm_plan_versions",
        null=True,
        blank=True
    )

    schedule_method = models.CharField(
        max_length=20,
        choices=ScheduleMethod.choices,
        default=ScheduleMethod.FIXED
    )

    frequency_value = models.PositiveIntegerField()

    frequency_unit = models.CharField(
        max_length=10,
        choices=FrequencyUnit.choices
    )

    start_date = models.DateField()

    effective_from = models.DateField(
        null=True,
        blank=True
    )

    effective_to = models.DateField(
        null=True,
        blank=True
     )

    activated_at = models.DateTimeField(
        null=True,
        blank=True
    )

    lead_time_days = models.PositiveIntegerField(
        default=0
    )

    target_scope = models.CharField(
        max_length=30,
        choices=TargetScope.choices,
        default=TargetScope.EXACT
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT
    )

    description = models.TextField(
        blank=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        db_table = "pm_plan_versions"

        ordering = [
            "pm_plan",
            "version_number"
        ]

        constraints = [
            # شماره نسخه در هر PMPlan نباید تکراری باشد.
            models.UniqueConstraint(
                fields=["pm_plan", "version_number"],
                name="uq_pm_plan_version_number"
            ),

            # هر PMPlan حداکثر یک نسخه DRAFT داشته باشد.
            models.UniqueConstraint(
                fields=["pm_plan"],
                condition=models.Q(status="DRAFT"),
                name="uq_pm_plan_single_draft_version"
            ),

            # هر PMPlan حداکثر یک نسخه ACTIVE داشته باشد.
            models.UniqueConstraint(
                fields=["pm_plan"],
                condition=models.Q(status="ACTIVE"),
                name="uq_pm_plan_single_active_version"
            ),

            models.CheckConstraint(
                condition=(
                    models.Q(
                        equipment__isnull=False,
                        functional_location__isnull=True
                    )
                    |
                    models.Q(
                        equipment__isnull=True,
                        functional_location__isnull=False
                    )
                ),
                name="ck_pm_version_exactly_one_target"
            ),

            models.CheckConstraint(
                condition=models.Q(frequency_value__gt=0),
                name="ck_pm_version_frequency_positive"
            ),

            models.CheckConstraint(
                condition=(
                    models.Q(equipment__isnull=True)
                    |
                    models.Q(target_scope="EXACT")
                ),
                name="ck_pm_version_equipment_exact_scope"
            ),
        ]

        verbose_name = "نسخه برنامه تعمیرات پیشگیرانه"
        verbose_name_plural = "نسخه‌های برنامه تعمیرات پیشگیرانه"

    def clean(self):
        from django.core.exceptions import ValidationError

        errors = {}

                # جلوگیری از تغییر تنظیمات نسخه پس از خروج از حالت DRAFT
        if self.pk:
            old_version = (
                PMPlanVersion.objects
                .filter(pk=self.pk)
                .first()
            )

            if old_version and old_version.status != self.Status.DRAFT:

                protected_fields = [
                    "pm_plan_id",
                    "version_number",
                    "job_plan_revision_id",
                    "equipment_id",
                    "functional_location_id",
                    "schedule_method",
                    "frequency_value",
                    "frequency_unit",
                    "start_date",
                    "lead_time_days",
                    "target_scope",
                    "description",
                    "effective_from",
                ]

                for field in protected_fields:
                    # زمان فعال‌سازی پس از ثبت، غیرقابل تغییر است
                    if (
                        old_version.activated_at
                        and self.activated_at != old_version.activated_at
                    ):
                        errors["activated_at"] = (
                            "زمان فعال‌سازی نسخه قابل تغییر نیست."
                        )

                    # تاریخ پایان اعتبار فقط هنگام نهایی‌سازی نسخه قابل ثبت است
                    if self.effective_to != old_version.effective_to:

                        can_set_effective_to = (
                            old_version.status in [
                                self.Status.ACTIVE,
                                self.Status.ON_HOLD,
                            ]
                            and self.status in [
                                self.Status.SUPERSEDED,
                                self.Status.CLOSED,
                            ]
                            and old_version.effective_to is None
                            and self.effective_to is not None
                        )

                        if not can_set_effective_to:
                            errors["effective_to"] = (
                                "تاریخ پایان اعتبار فقط هنگام جایگزینی یا بستن نسخه قابل ثبت است."
                            )
                    if getattr(self, field) != getattr(old_version, field):
                        errors[field.replace("_id", "")] = (
                            "تنظیمات نسخه پس از فعال‌سازی یا نهایی‌شدن قابل تغییر نیست."
                        )

        if self.pm_plan_id and self.job_plan_revision_id:
            if (
                self.pm_plan.site_id
                != self.job_plan_revision.job_plan.site_id
            ):
                errors["job_plan_revision"] = (
                    "نسخه دستورالعمل باید متعلق به Site برنامه باشد."
                )

        if self.equipment_id and self.pm_plan_id:
            if self.equipment.site_id != self.pm_plan.site_id:
                errors["equipment"] = (
                    "تجهیز باید متعلق به Site برنامه باشد."
                )

        if self.functional_location_id and self.pm_plan_id:
            if (
                self.functional_location.site_id
                != self.pm_plan.site_id
            ):
                errors["functional_location"] = (
                    "Functional Location باید متعلق به Site برنامه باشد."
                )

            # برنامه غیرفعال نمی‌تواند نسخه فعال داشته باشد
        if (
            self.status == self.Status.ACTIVE
            and self.pm_plan_id
            and not self.pm_plan.is_active
        ):
            errors["pm_plan"] = (
                "برای برنامه غیرفعال نمی‌توان نسخه فعال ایجاد کرد."
            )

        # برای هدف Functional Location در دامنه EXACT،
        # هدف اجرایی باید همان Functional Location باشد.
        if (
            self.functional_location_id
            and self.target_scope == self.TargetScope.EXACT
            and self.equipment_id
        ):
            errors["target_scope"] = (
                "در دامنه EXACT برای Functional Location نباید Equipment تعیین شود."
            )

        if (
            self.equipment_id
            and self.target_scope != self.TargetScope.EXACT
        ):
            errors["target_scope"] = (
                "برای هدف از نوع Equipment فقط دامنه EXACT مجاز است."
            )

        if (
            self.status == self.Status.ACTIVE
            and self.job_plan_revision_id
            and self.job_plan_revision.status
            != JobPlanRevision.Status.APPROVED
        ):
            errors["job_plan_revision"] = (
                "برای فعال‌سازی نسخه PM، نسخه دستورالعمل باید تأیید شده باشد."
            )

        # کنترل چرخه عمر نسخه
        if self.pk:
            old_version = (
                PMPlanVersion.objects
                .filter(pk=self.pk)
                .first()
            )

            if old_version and old_version.status != self.status:

                allowed_transitions = {
                    self.Status.DRAFT: [
                        self.Status.ACTIVE,
                        self.Status.CLOSED,
                    ],
                    self.Status.ACTIVE: [
                        self.Status.ON_HOLD,
                        self.Status.SUPERSEDED,
                        self.Status.CLOSED,
                    ],
                    self.Status.ON_HOLD: [
                        self.Status.ACTIVE,
                        self.Status.SUPERSEDED,
                        self.Status.CLOSED,
                    ],
                    self.Status.SUPERSEDED: [],
                    self.Status.CLOSED: [],
                }

                allowed = allowed_transitions.get(
                    old_version.status,
                    []
                )

                if self.status not in allowed:
                    errors["status"] = (
                        f"انتقال از وضعیت {old_version.status} "
                        f"به {self.status} مجاز نیست."
                    )

        # اعتبارسنجی بازه زمانی نسخه
        if (
            self.effective_from
            and self.effective_to
            and self.effective_to < self.effective_from
        ):
            errors["effective_to"] = (
                "تاریخ پایان اعتبار نسخه نمی‌تواند قبل از تاریخ شروع آن باشد."
            )

        # نسخه فعال باید تاریخ شروع اعتبار داشته باشد
        if (
            self.status == self.Status.ACTIVE
            and not self.effective_from
        ):
            errors["effective_from"] = (
                "برای فعال‌سازی نسخه، تاریخ شروع اعتبار الزامی است."
            )

        # نسخه فعال باید زمان فعال‌سازی داشته باشد
        if (
            self.status == self.Status.ACTIVE
            and not self.activated_at
        ):
            errors["activated_at"] = (
                "برای نسخه فعال، زمان فعال‌سازی الزامی است."
            )

        # نسخه ACTIVE نباید تاریخ پایان اعتبار داشته باشد
        if (
            self.status == self.Status.ACTIVE
            and self.effective_to
        ):
            errors["effective_to"] = (
                "نسخه فعال نباید تاریخ پایان اعتبار داشته باشد."
            )

        # نسخه SUPERSEDED باید تاریخ پایان اعتبار داشته باشد
        if (
            self.status == self.Status.SUPERSEDED
            and not self.effective_to
        ):
            errors["effective_to"] = (
                "نسخه جایگزین‌شده باید تاریخ پایان اعتبار داشته باشد."
            )

        # تاریخ پایان اعتبار نباید در آینده باشد
        if (
            self.status == self.Status.SUPERSEDED
            and self.effective_to
            and self.effective_to > timezone.localdate()
        ):
            errors["effective_to"] = (
                "تاریخ پایان اعتبار نسخه جایگزین‌شده نمی‌تواند در آینده باشد."
            )


        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return (
            f"{self.pm_plan.code} "
            f"- Version {self.version_number}"
        )


class PMPlanTarget(models.Model):

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    pm_plan_version = models.ForeignKey(
        PMPlanVersion,
        on_delete=models.PROTECT,
        related_name="targets",
    )

    equipment = models.ForeignKey(
        "assets.Equipment",
        on_delete=models.PROTECT,
        related_name="pm_plan_targets",
        null=True,
        blank=True
    )

    functional_location = models.ForeignKey(
        "assets.FunctionalLocation",
        on_delete=models.PROTECT,
        related_name="pm_plan_targets",
        null=True,
        blank=True
    )

    matched_functional_location = models.ForeignKey(
        "assets.FunctionalLocation",
        on_delete=models.PROTECT,
        related_name="matched_pm_plan_targets",
        null=True,
        blank=True
    )

    anchor_date = models.DateField()

    next_due_date = models.DateField()

    last_completed_at = models.DateTimeField(
        null=True,
        blank=True
    )

    is_active = models.BooleanField(
        default=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        db_table = "pm_plan_targets"

        ordering = [
            "pm_plan_version",
            "next_due_date"
        ]

        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(
                        equipment__isnull=False,
                        functional_location__isnull=True
                    )
                    |
                    models.Q(
                        equipment__isnull=True,
                        functional_location__isnull=False
                    )
                ),
                name="ck_pm_target_exactly_one_asset"
            ),

            models.CheckConstraint(
                condition=(
                    models.Q(
                        matched_functional_location__isnull=True
                    )
                    |
                    models.Q(
                        equipment__isnull=False
                    )
                ),
                name="ck_pm_target_match_requires_equipment"
            ),

            models.CheckConstraint(
                condition=models.Q(
                    next_due_date__gte=models.F("anchor_date")
                ),
                name="ck_pm_target_due_after_anchor"
            ),

            models.UniqueConstraint(
                fields=["pm_plan_version", "equipment"],
                condition=models.Q(equipment__isnull=False),
                name="uq_pm_target_plan_equipment"
            ),

            models.UniqueConstraint(
                fields=["pm_plan_version", "functional_location"],
                condition=models.Q(
                    functional_location__isnull=False
                ),
                name="uq_pm_target_plan_floc"
            )
        ]

        verbose_name = "هدف برنامه تعمیرات پیشگیرانه"
        verbose_name_plural = "اهداف برنامه تعمیرات پیشگیرانه"

    def clean(self):
        super().clean()

        errors = {}

        version = self.pm_plan_version
        plan = version.pm_plan

        # 1. Site alignment
        if self.equipment and self.equipment.site_id != plan.site_id:
            errors["equipment"] = (
                "Equipment must belong to the same Site as the PM Plan."
            )

        if (
            self.functional_location
            and self.functional_location.site_id != plan.site_id
        ):
            errors["functional_location"] = (
                "Functional Location must belong to the same Site as the PM Plan."
            )

        if (
            self.matched_functional_location
            and self.matched_functional_location.site_id != plan.site_id
        ):
            errors["matched_functional_location"] = (
                "Matched Functional Location must belong to the same Site."
            )

        # 2. Direct Equipment target
        if version.equipment_id:
            if (
                self.equipment_id != version.equipment_id
                or self.functional_location_id
                or self.matched_functional_location_id
            ):
                errors["equipment"] = (
                    "Target must match the Equipment defined in the PM Plan Version."
                )

        # 3. Exact Functional Location target
        elif version.target_scope == version.TargetScope.EXACT:
            if (
                self.functional_location_id != version.functional_location_id
                or self.equipment_id
                or self.matched_functional_location_id
            ):
                errors["functional_location"] = (
                    "Target must match the exact Functional Location "
                    "defined in the PM Plan Version."
                )

        # 4. Descendant Equipment targets
        elif version.target_scope == version.TargetScope.DESCENDANT_EQUIPMENT:
            if (
                not self.equipment_id
                or self.functional_location_id
                or not self.matched_functional_location_id
            ):
                errors["equipment"] = (
                    "Descendant scope requires an Equipment and its matched "
                    "Functional Location."
                )
            else:
                if (
                    self.equipment.functional_location_id
                    != self.matched_functional_location_id
                ):
                    errors["matched_functional_location"] = (
                        "Matched Functional Location must be the Equipment's "
                        "current Functional Location."
                    )

                root = version.functional_location
                current = self.matched_functional_location
                is_descendant = False

                while current:
                    if current.pk == root.pk:
                        is_descendant = True
                        break

                    current = current.parent

                if not is_descendant:
                    errors["matched_functional_location"] = (
                        "Matched Functional Location must be the root "
                        "Functional Location or one of its descendants."
                    )

        # 5. Date consistency
        if (
            self.anchor_date
            and self.next_due_date
            and self.next_due_date < self.anchor_date
        ):
            errors["next_due_date"] = (
                "Next due date cannot be earlier than the anchor date."
            )

        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return (
            f"{self.pm_plan_version} - "
            f"{self.equipment or self.functional_location}"
        )

class PMOccurrence(models.Model):

    class Status(models.TextChoices):
        PLANNED = "PLANNED", "برنامه‌ریزی شده"
        WORK_ORDER_CREATED = (
            "WORK_ORDER_CREATED",
            "دستور کار ایجاد شده"
        )
        COMPLETED = "COMPLETED", "تکمیل شده"
        SKIPPED = "SKIPPED", "انجام نشده با مجوز"
        CANCELLED = "CANCELLED", "لغو شده"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    pm_plan_target = models.ForeignKey(
        PMPlanTarget,
        on_delete=models.PROTECT,
        related_name="occurrences"
    )

    job_plan_revision = models.ForeignKey(
        JobPlanRevision,
        on_delete=models.PROTECT,
        related_name="pm_occurrences"
    )

    due_date = models.DateField()

    status = models.CharField(
        max_length=30,
        choices=Status.choices,
        default=Status.PLANNED
    )

    work_order = models.OneToOneField(
        "work_orders.WorkOrder",
        on_delete=models.PROTECT,
        related_name="pm_occurrence",
        null=True,
        blank=True
    )

    completed_at = models.DateTimeField(
        null=True,
        blank=True
    )

    completion_note = models.TextField(
        blank=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        db_table = "pm_occurrences"

        ordering = [
            "due_date",
            "created_at"
        ]

        constraints = [
            models.UniqueConstraint(
                fields=["pm_plan_target", "due_date"],
                name="uq_pm_occurrence_target_due_date"
            )
        ]

        verbose_name = "نوبت تعمیرات پیشگیرانه"
        verbose_name_plural = "نوبت‌های تعمیرات پیشگیرانه"

    def clean(self):
        from django.core.exceptions import ValidationError

        errors = {}

        target = None
        version = None
        plan = None

        if self.pm_plan_target_id:
            target = self.pm_plan_target
            version = target.pm_plan_version
            plan = version.pm_plan

            # نسخه دستورالعمل باید با نسخه متصل به PM Plan Version یکسان باشد
            if (
                self.job_plan_revision_id
                and self.job_plan_revision_id != version.job_plan_revision_id
            ):
                errors["job_plan_revision"] = (
                    "نسخه دستورالعمل باید با نسخه متصل به PM Plan Version یکسان باشد."
                )

        # کنترل Work Order متصل
        if self.work_order_id and target and plan:

            work_order = self.work_order

            if work_order.site_id != plan.site_id:
                errors["work_order"] = (
                    "Site دستور کار باید با Site برنامه PM یکسان باشد."
                )

            if work_order.work_type != "PREVENTIVE":
                errors["work_order"] = (
                    "نوع Work Order باید PREVENTIVE باشد."
                )

            if target.equipment_id:
                if work_order.equipment_id != target.equipment_id:
                    errors["work_order"] = (
                        "تجهیز Work Order باید با تجهیز هدف PM یکسان باشد."
                    )

            elif target.functional_location_id:
                if (
                    work_order.functional_location_id
                    != target.functional_location_id
                ):
                    errors["work_order"] = (
                        "Functional Location دستور کار باید با هدف PM یکسان باشد."
                    )

        # وضعیت PLANNED نباید Work Order داشته باشد
        if (
            self.status == self.Status.PLANNED
            and self.work_order_id
        ):
            errors["status"] = (
                "نوبت PLANNED نباید Work Order متصل داشته باشد."
            )

        # وضعیت WORK_ORDER_CREATED باید Work Order داشته باشد
        if (
            self.status == self.Status.WORK_ORDER_CREATED
            and not self.work_order_id
        ):
            errors["work_order"] = (
                "برای این وضعیت باید Work Order متصل باشد."
            )

        # وضعیت COMPLETED باید زمان تکمیل و Work Order داشته باشد
        if self.status == self.Status.COMPLETED:

            if not self.completed_at:
                errors["completed_at"] = (
                    "برای نوبت تکمیل‌شده، زمان تکمیل الزامی است."
                )

            if not self.work_order_id:
                errors["work_order"] = (
                    "برای تکمیل نوبت PM، وجود Work Order الزامی است."
                )

        # وضعیت‌های غیرتکمیل‌شده نباید زمان تکمیل داشته باشند
        elif self.completed_at:
            errors["completed_at"] = (
                "زمان تکمیل فقط برای وضعیت COMPLETED مجاز است."
            )

        # وضعیت‌های نهایی نباید Work Order متصل داشته باشند
        if (
            self.status in [
                self.Status.SKIPPED,
                self.Status.CANCELLED
            ]
            and self.work_order_id
        ):
            errors["work_order"] = (
                "برای نوبت Skip یا Cancel نباید Work Order متصل وجود داشته باشد."
            )

        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return (
            f"PM Occurrence - "
            f"{self.pm_plan_target_id} - "
            f"{self.due_date}"
        )
