from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("assets", "0001_initial"),
        ("preventive_maintenance", "0008_alter_pmplantarget_pm_plan_version"),
    ]

    operations = [
        migrations.AddConstraint(
            model_name="pmplanversion",
            constraint=models.UniqueConstraint(
                condition=models.Q(("status", "DRAFT")),
                fields=("pm_plan",),
                name="uq_pm_plan_single_draft_version",
            ),
        ),
    ]