
import uuid

from django.db import models
from django.conf import settings

class Organization(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    code = models.CharField(
        max_length=30,
        unique=True,
        verbose_name="کد سازمان"
    )

    name = models.CharField(
        max_length=200,
        verbose_name="نام سازمان"
    )

    name_en = models.CharField(
        max_length=200,
        blank=True,
        verbose_name="نام انگلیسی"
    )

    description = models.TextField(
        blank=True,
        verbose_name="توضیحات"
    )

    is_active = models.BooleanField(
        default=True,
        verbose_name="فعال"
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="تاریخ ایجاد"
    )

    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name="آخرین به‌روزرسانی"
    )

    class Meta:
        db_table = "organizations"
        ordering = ["code"]
        verbose_name = "سازمان"
        verbose_name_plural = "سازمان‌ها"

    def __str__(self):
        return f"{self.code} - {self.name}"


class Site(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="sites",
        verbose_name="سازمان"
    )

    code = models.CharField(
        max_length=30,
        verbose_name="کد سایت"
    )

    name = models.CharField(
        max_length=200,
        verbose_name="نام سایت"
    )

    name_en = models.CharField(
        max_length=200,
        blank=True,
        verbose_name="نام انگلیسی"
    )

    city = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="شهر"
    )

    address = models.TextField(
        blank=True,
        verbose_name="آدرس"
    )

    is_active = models.BooleanField(
        default=True,
        verbose_name="فعال"
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="تاریخ ایجاد"
    )

    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name="آخرین به‌روزرسانی"
    )

    class Meta:
        db_table = "sites"
        ordering = ["organization", "code"]
        verbose_name = "سایت"
        verbose_name_plural = "سایت‌ها"
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "code"],
                name="uq_site_org_code"
            )
        ]

    def __str__(self):
        return f"{self.code} - {self.name}"


class Department(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    site = models.ForeignKey(
        Site,
        on_delete=models.PROTECT,
        related_name="departments",
        verbose_name="سایت"
    )

    code = models.CharField(
        max_length=30,
        verbose_name="کد واحد"
    )

    name = models.CharField(
        max_length=200,
        verbose_name="نام واحد"
    )

    name_en = models.CharField(
        max_length=200,
        blank=True,
        verbose_name="نام انگلیسی"
    )

    description = models.TextField(
        blank=True,
        verbose_name="توضیحات"
    )

    is_active = models.BooleanField(
        default=True,
        verbose_name="فعال"
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="تاریخ ایجاد"
    )

    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name="آخرین به‌روزرسانی"
    )

    class Meta:
        db_table = "departments"
        ordering = ["site", "code"]
        verbose_name = "واحد سازمانی"
        verbose_name_plural = "واحدهای سازمانی"
        constraints = [
            models.UniqueConstraint(
                fields=["site", "code"],
                name="uq_department_site_code"
            )
        ]

    def __str__(self):
        return f"{self.code} - {self.name}"
