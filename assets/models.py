
import uuid
from django.core.exceptions import ValidationError
from django.db import models


class FunctionalLocation(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    site = models.ForeignKey(
        "organization.Site",
        on_delete=models.PROTECT,
        related_name="functional_locations"
    )

    parent = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="children"
    )

    code = models.CharField(max_length=50)
    name = models.CharField(max_length=200)
    name_en = models.CharField(max_length=200, blank=True)

    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    
    def clean(self):
        super().clean()

        if not self.parent_id:
            return

        parent = (
            FunctionalLocation.objects
            .filter(pk=self.parent_id)
            .only("id", "site_id", "parent_id")
            .first()
        )

        if parent is None:
            return

        if parent.site_id != self.site_id:
            raise ValidationError({
                "parent": (
                    "Parent Functional Location must belong to the same Site."
                )
            })

        if self.pk:
            current_parent = parent

            while current_parent is not None:
                if current_parent.pk == self.pk:
                    raise ValidationError({
                        "parent": (
                            "Circular hierarchy is not allowed."
                        )
                    })

                if not current_parent.parent_id:
                    break

                current_parent = (
                    FunctionalLocation.objects
                    .filter(pk=current_parent.parent_id)
                    .only("id", "site_id", "parent_id")
                    .first()
                )


    class Meta:
        db_table = "functional_locations"
        ordering = ["site", "code"]
        constraints = [
            models.UniqueConstraint(
                fields=["site", "code"],
                name="uq_floc_site_code"
            )
        ]
        verbose_name = "موقعیت عملیاتی"
        verbose_name_plural = "موقعیت‌های عملیاتی"

    def __str__(self):
        return f"{self.code} - {self.name}"


class EquipmentClass(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    code = models.CharField(max_length=30, unique=True)
    name = models.CharField(max_length=150)
    name_en = models.CharField(max_length=150, blank=True)

    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "equipment_classes"
        ordering = ["code"]
        verbose_name = "کلاس تجهیز"
        verbose_name_plural = "کلاس‌های تجهیزات"

    def __str__(self):
        return f"{self.code} - {self.name}"


class EquipmentType(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    equipment_class = models.ForeignKey(
        EquipmentClass,
        on_delete=models.PROTECT,
        related_name="equipment_types"
    )

    code = models.CharField(max_length=30)
    name = models.CharField(max_length=150)
    name_en = models.CharField(max_length=150, blank=True)

    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "equipment_types"
        ordering = ["equipment_class", "code"]
        constraints = [
            models.UniqueConstraint(
                fields=["equipment_class", "code"],
                name="uq_equipment_type_class_code"
            )
        ]
        verbose_name = "نوع تجهیز"
        verbose_name_plural = "انواع تجهیزات"

    def __str__(self):
        return f"{self.code} - {self.name}"



class Equipment(models.Model):

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "در سرویس"
        STANDBY = "STANDBY", "آماده‌به‌کار"
        OUT_OF_SERVICE = "OUT_OF_SERVICE", "خارج از سرویس"
        DECOMMISSIONED = "DECOMMISSIONED", "اسقاط‌شده"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    site = models.ForeignKey(
        "organization.Site",
        on_delete=models.PROTECT,
        related_name="equipment"
    )

    functional_location = models.ForeignKey(
        FunctionalLocation,
        on_delete=models.PROTECT,
        related_name="equipment"
    )

    equipment_type = models.ForeignKey(
        EquipmentType,
        on_delete=models.PROTECT,
        related_name="equipment"
    )

    tag_number = models.CharField(max_length=50)
    name = models.CharField(max_length=200)
    name_en = models.CharField(max_length=200, blank=True)

    manufacturer = models.CharField(max_length=150, blank=True)
    model_number = models.CharField(max_length=100, blank=True)
    serial_number = models.CharField(max_length=100, blank=True)

    installation_date = models.DateField(null=True, blank=True)

    status = models.CharField(
        max_length=30,
        choices=Status.choices,
        default=Status.ACTIVE
    )

    criticality = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        help_text="مقدار پیشنهادی بین 1 تا 5"
    )

    description = models.TextField(blank=True)

    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def clean(self):
        super().clean()

        if self.site_id and self.functional_location_id:
            location_site_id = (
                FunctionalLocation.objects
                .filter(pk=self.functional_location_id)
                .values_list("site_id", flat=True)
                .first()
            )

            if (
                location_site_id is not None
                and location_site_id != self.site_id
            ):
                raise ValidationError({
                    "functional_location": (
                        "موقعیت عملیاتی باید متعلق به همان سایت تجهیز باشد."
                    )
                })

    class Meta:
        db_table = "equipment"
        ordering = ["site", "tag_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["site", "tag_number"],
                name="uq_equipment_site_tag"
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(criticality__isnull=True) |
                    models.Q(criticality__gte=1, criticality__lte=5)
                ),
                name="ck_equipment_criticality_1_5"
            )
        ]
        indexes = [
            models.Index(
                fields=["site", "status"],
                name="ix_equipment_site_status"
            ),
            models.Index(
                fields=["tag_number"],
                name="ix_equipment_tag"
            )
        ]
        verbose_name = "تجهیز"
        verbose_name_plural = "تجهیزات"

    def __str__(self):
        return f"{self.tag_number} - {self.name}"
