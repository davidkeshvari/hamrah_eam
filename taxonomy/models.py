import uuid

from django.db import models


class TaxonomyCode(models.Model):

    class TaxonomyType(models.TextChoices):
        FAILURE_MODE = "FAILURE_MODE", "حالت خرابی"
        FAILURE_MECHANISM = "FAILURE_MECHANISM", "مکانیزم خرابی"
        FAILURE_CAUSE = "FAILURE_CAUSE", "علت خرابی"
        FAILURE_EFFECT = "FAILURE_EFFECT", "اثر خرابی"
        FAILURE_ACTION = "FAILURE_ACTION", "اقدام اصلاحی"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    taxonomy_type = models.CharField(
        max_length=30,
        choices=TaxonomyType.choices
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
        db_table = "taxonomy_codes"
        ordering = ["taxonomy_type", "code"]
        verbose_name = "کد طبقه‌بندی"
        verbose_name_plural = "کدهای طبقه‌بندی"

        constraints = [
            models.UniqueConstraint(
                fields=["taxonomy_type", "code"],
                name="uq_taxonomy_type_code"
            )
        ]

        indexes = [
            models.Index(
                fields=["taxonomy_type", "is_active"],
                name="ix_taxonomy_type_active"
            )
        ]

    def __str__(self):
        return f"{self.code} - {self.name}"