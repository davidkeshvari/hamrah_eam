
import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models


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
