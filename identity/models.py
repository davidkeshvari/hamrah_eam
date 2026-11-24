
import uuid

from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class User(AbstractUser):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    employee_no = models.CharField(
        max_length=50,
        blank=True,
        null=True,
        unique=True,
    )

    def __str__(self):
        return self.username


class UserSiteAccess(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    user = models.ForeignKey(
        "identity.User",
        on_delete=models.CASCADE,
        related_name="site_accesses",
    )

    site = models.ForeignKey(
        "organization.Site",
        on_delete=models.CASCADE,
        related_name="user_accesses",
    )

    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "user_site_access"
        ordering = ["user", "site"]

        constraints = [
            models.UniqueConstraint(
                fields=["user", "site"],
                name="uq_user_site_access",
            )
        ]

    def __str__(self):
        return f"{self.user.username} - {self.site.code}"


class UserDepartmentAssignment(models.Model):

    class Role(models.TextChoices):
        MEMBER = "MEMBER", "عضو واحد"
        SUPERVISOR = "SUPERVISOR", "سرپرست واحد"
        ENGINEER = "ENGINEER", "مهندس واحد"
        MANAGER = "MANAGER", "مدیر واحد"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    user = models.ForeignKey(
        "identity.User",
        on_delete=models.CASCADE,
        related_name="department_assignments",
        verbose_name="کاربر",
    )

    department = models.ForeignKey(
        "organization.Department",
        on_delete=models.PROTECT,
        related_name="user_assignments",
        verbose_name="واحد سازمانی",
    )

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.MEMBER,
        verbose_name="نقش در واحد",
    )

    is_primary = models.BooleanField(
        default=False,
        verbose_name="واحد اصلی",
    )

    is_active = models.BooleanField(
        default=True,
        verbose_name="عضویت فعال",
    )

    valid_from = models.DateTimeField(
        default=timezone.now,
        verbose_name="شروع اعتبار",
    )

    valid_until = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="پایان اعتبار",
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="تاریخ ایجاد",
    )

    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name="آخرین به‌روزرسانی",
    )

    class Meta:
        db_table = "user_department_assignments"

        ordering = [
            "user",
            "department",
        ]

        verbose_name = "عضویت کاربر در واحد"
        verbose_name_plural = "عضویت کاربران در واحدها"

        constraints = [
            models.UniqueConstraint(
                fields=["user", "department"],
                name="uq_user_department_assignment",
            )
        ]

        indexes = [
            models.Index(
                fields=["user", "is_active"],
                name="idx_uda_user_active",
            ),
            models.Index(
                fields=["department", "role", "is_active"],
                name="idx_uda_dept_role_active",
            ),
        ]

    def clean(self):
        super().clean()

        if not self.department_id or not self.user_id:
            return

        department = self.department
        user = self.user

        # Active membership requires an active department.
        if self.is_active and not department.is_active:
            raise ValidationError({
                "department": (
                    "امکان عضویت فعال در واحد غیرفعال وجود ندارد."
                )
            })

        # Active membership requires an active site.
        if self.is_active and not department.site.is_active:
            raise ValidationError({
                "department": (
                    "امکان عضویت فعال در سایت غیرفعال وجود ندارد."
                )
            })

        # Validate date range.
        if (
            self.valid_until
            and self.valid_from
            and self.valid_until < self.valid_from
        ):
            raise ValidationError({
                "valid_until": (
                    "تاریخ پایان نمی‌تواند قبل از تاریخ شروع باشد."
                )
            })

        # Active membership requires active site access,
        # except for superusers.
        if self.is_active and not user.is_superuser:

            has_site_access = user.site_accesses.filter(
                site_id=department.site_id,
                is_active=True,
            ).exists()

            if not has_site_access:
                raise ValidationError(
                    "کاربر به سایت این واحد دسترسی فعال ندارد."
                )

        # Only one active primary department per user per site.
        if self.is_active and self.is_primary:

            duplicate_primary = (
                UserDepartmentAssignment.objects.filter(
                    user_id=self.user_id,
                    department__site_id=department.site_id,
                    is_active=True,
                    is_primary=True,
                )
                .exclude(pk=self.pk)
            )

            if duplicate_primary.exists():
                raise ValidationError({
                    "is_primary": (
                        "کاربر در این سایت از قبل یک واحد اصلی فعال دارد."
                    )
                })

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return (
            f"{self.user.username} - "
            f"{self.department.code} - "
            f"{self.get_role_display()}"
        )
