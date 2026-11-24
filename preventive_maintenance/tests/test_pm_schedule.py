from datetime import date

from preventive_maintenance.services import (
    calculate_pm_schedule_status,
    get_active_pm_schedule_statuses,
)

from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from identity.models import User
from organization.models import Organization, Site

from preventive_maintenance.models import (
    JobPlan,
    JobPlanRevision,
    PMPlan,
    PMPlanTarget,
    PMPlanVersion,
)
from django.urls import reverse
from assets.models import (
    Equipment,
    EquipmentClass,
    EquipmentType,
    FunctionalLocation,
)

class PMScheduleStatusTests(TestCase):

    def test_before_lead_time(self):

        result = calculate_pm_schedule_status(
            start_date=date(2026, 11, 27),
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            lead_time_days=7,
            reference_date=date(2026, 11, 19),
        )

        self.assertEqual(
            result["status"],
            "UPCOMING",
        )

        self.assertEqual(
            result["due_date"],
            date(2026, 11, 27),
        )

        self.assertEqual(
            result["occurrence_number"],
            1,
        )

    def test_lead_time_starts(self):

        result = calculate_pm_schedule_status(
            start_date=date(2026, 11, 27),
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            lead_time_days=7,
            reference_date=date(2026, 11, 20),
        )

        self.assertEqual(
            result["status"],
            "DUE",
        )

        self.assertEqual(
            result["action_date"],
            date(2026, 11, 20),
        )

    def test_due_date(self):

        result = calculate_pm_schedule_status(
            start_date=date(2026, 11, 27),
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            lead_time_days=7,
            reference_date=date(2026, 11, 27),
        )

        self.assertEqual(
            result["status"],
            "DUE",
        )

    def test_after_due_date(self):

        result = calculate_pm_schedule_status(
            start_date=date(2026, 11, 27),
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            lead_time_days=7,
            reference_date=date(2026, 11, 28),
        )

        self.assertEqual(
            result["status"],
            "OVERDUE",
        )

    def test_daily_frequency(self):

        result = calculate_pm_schedule_status(
            start_date=date(2026, 11, 20),
            frequency_value=2,
            frequency_unit=PMPlanVersion.FrequencyUnit.DAY,
            lead_time_days=1,
            reference_date=date(2026, 11, 24),
        )

        self.assertEqual(
            result["due_date"],
            date(2026, 11, 24),
        )

        self.assertEqual(
            result["occurrence_number"],
            3,
        )

        self.assertEqual(
            result["status"],
            "DUE",
        )

    def test_month_end(self):

        result = calculate_pm_schedule_status(
            start_date=date(2026, 1, 31),
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            lead_time_days=7,
            reference_date=date(2026, 2, 28),
        )

        self.assertEqual(
            result["due_date"],
            date(2026, 2, 28),
        )

        self.assertEqual(
            result["occurrence_number"],
            2,
        )

    def test_leap_year_month_end(self):

        result = calculate_pm_schedule_status(
            start_date=date(2024, 1, 31),
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            lead_time_days=7,
            reference_date=date(2024, 2, 29),
        )

        self.assertEqual(
            result["due_date"],
            date(2024, 2, 29),
        )

    def test_zero_frequency_is_rejected(self):

        with self.assertRaises(ValueError):

            calculate_pm_schedule_status(
                start_date=date(2026, 11, 20),
                frequency_value=0,
                frequency_unit=PMPlanVersion.FrequencyUnit.DAY,
                lead_time_days=0,
                reference_date=date(2026, 11, 20),
            )

    def test_negative_frequency_is_rejected(self):

        with self.assertRaises(ValueError):

            calculate_pm_schedule_status(
                start_date=date(2026, 11, 20),
                frequency_value=-1,
                frequency_unit=PMPlanVersion.FrequencyUnit.DAY,
                lead_time_days=0,
                reference_date=date(2026, 11, 20),
            )

    def test_negative_lead_time_is_rejected(self):

        with self.assertRaises(ValueError):

            calculate_pm_schedule_status(
                start_date=date(2026, 11, 20),
                frequency_value=1,
                frequency_unit=PMPlanVersion.FrequencyUnit.DAY,
                lead_time_days=-1,
                reference_date=date(2026, 11, 20),
            )

    def test_pm_due_status_before_lead_time(self):

        result = calculate_pm_due_status(
            due_date=date(2026, 11, 27),
            lead_time_days=7,
            reference_date=date(2026, 11, 19),
        )

        self.assertEqual(
            result["status"],
            "UPCOMING",
        )

        self.assertEqual(
            result["action_date"],
            date(2026, 11, 20),
        )


    def test_pm_due_status_at_action_date(self):

        result = calculate_pm_due_status(
            due_date=date(2026, 11, 27),
            lead_time_days=7,
            reference_date=date(2026, 11, 20),
        )

        self.assertEqual(
            result["status"],
            "DUE",
        )


    def test_pm_due_status_at_due_date(self):

        result = calculate_pm_due_status(
            due_date=date(2026, 11, 27),
            lead_time_days=7,
            reference_date=date(2026, 11, 27),
        )

        self.assertEqual(
            result["status"],
            "DUE",
        )


    def test_pm_due_status_after_due_date(self):

        result = calculate_pm_due_status(
            due_date=date(2026, 11, 27),
            lead_time_days=7,
            reference_date=date(2026, 11, 28),
        )

        self.assertEqual(
            result["status"],
            "OVERDUE",
        )   

    def test_weekly_frequency(self):
        result = calculate_pm_schedule_status(
            start_date=date(2026, 11, 20),
            frequency_value=2,
            frequency_unit="WEEK",
            lead_time_days=7,
            reference_date=date(2026, 12, 1),
        )

        self.assertEqual(result["status"], "OVERDUE")
        self.assertEqual(result["due_date"], date(2026, 11, 20))
        self.assertEqual(result["action_date"], date(2026, 11, 13))
        self.assertEqual(result["occurrence_number"], 1)


    def test_yearly_frequency(self):
        result = calculate_pm_schedule_status(
            start_date=date(2026, 11, 20),
            frequency_value=1,
            frequency_unit="YEAR",
            lead_time_days=7,
            reference_date=date(2027, 1, 1),
        )

        self.assertEqual(result["status"], "OVERDUE")
        self.assertEqual(result["due_date"], date(2026, 11, 20))
        self.assertEqual(result["action_date"], date(2026, 11, 13))
        self.assertEqual(result["occurrence_number"], 1)


    def test_unsupported_frequency_unit_is_rejected(self):
        with self.assertRaises(ValueError):
            calculate_pm_schedule_status(
                start_date=date(2026, 11, 20),
                frequency_value=1,
                frequency_unit="INVALID",
                lead_time_days=7,
                reference_date=date(2026, 11, 20),
            )         

      

from datetime import date

from django.test import TestCase

from organization.models import Organization, Site
from preventive_maintenance.models import PMPlan, PMPlanVersion


from datetime import date
from django.utils import timezone
from django.test import TestCase

from identity.models import User
from organization.models import Organization, Site

from preventive_maintenance.models import (
    JobPlan,
    JobPlanRevision,
    PMPlan,
    PMPlanVersion,
)

from preventive_maintenance.services import (
    calculate_pm_due_status,
    calculate_pm_schedule_status,
    get_active_pm_schedule_statuses,
)


class ActivePMScheduleServiceTests(TestCase):

    def setUp(self):

        self.user = User.objects.create(
            username="pm_schedule_test_user",
        )

        self.organization = Organization.objects.create(
            code="TEST-ORG",
            name="Test Organization",
        )

        self.site = Site.objects.create(
            organization=self.organization,
            code="TEST-SITE",
            name="Test Site",
        )

        self.functional_location = FunctionalLocation.objects.create(
            site=self.site,
            code="FL-DB-TEST-001",
            name="Database Test Functional Location",
        )

        self.job_plan = JobPlan.objects.create(
            site=self.site,
            code="JP-DB-TEST-001",
            name="Database Test Job Plan",
        )

        self.job_plan_revision = JobPlanRevision.objects.create(
            job_plan=self.job_plan,
            revision_number=1,
            status=JobPlanRevision.Status.APPROVED,
            effective_from=date(2026, 11, 1),
            created_by=self.user,
            approved_by=self.user,
            approved_at=timezone.now(),
        )

        self.pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-DB-TEST-001",
            name="Database Schedule Test",
        )

    def test_active_pm_schedule_is_returned(self):

        version = PMPlanVersion.objects.create(
            pm_plan=self.pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.functional_location,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 18),
            effective_from=date(2026, 11, 18),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.ACTIVE,
            activated_at=timezone.now(),
        )
        PMPlanTarget.objects.create(
            pm_plan_version=version,
            functional_location=self.functional_location,
            anchor_date=date(2026, 11, 18),
            next_due_date=date(2026, 11, 18),
            is_active=True,
        )

        results = get_active_pm_schedule_statuses(
            reference_date=date(2026, 11, 20),
        )

        self.assertEqual(len(results), 1)

        result = results[0]

        self.assertEqual(
            result["pm_plan"],
            self.pm_plan,
        )

        self.assertEqual(
            result["version"],
            version,
        )

        self.assertEqual(
            result["status"],
            "OVERDUE",
        )

        self.assertEqual(
            result["due_date"],
            date(2026, 11, 18),
        )

        self.assertEqual(
            result["action_date"],
            date(2026, 11, 11),
        )

        self.assertIsNone(
            result["occurrence_number"],
        )      

    def test_active_pm_schedule_due_status(self):

        version = PMPlanVersion.objects.create(
            pm_plan=self.pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.functional_location,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 27),
            effective_from=date(2026, 11, 27),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.ACTIVE,
            activated_at=timezone.now(),
        )
        PMPlanTarget.objects.create(
            pm_plan_version=version,
            functional_location=self.functional_location,
            anchor_date=date(2026, 11, 27),
            next_due_date=date(2026, 11, 27),
            is_active=True,
        )
        results = get_active_pm_schedule_statuses(
            reference_date=date(2026, 11, 20),
        )

        self.assertEqual(len(results), 1)

        result = results[0]

        self.assertEqual(result["pm_plan"], self.pm_plan)
        self.assertEqual(result["version"], version)
        self.assertEqual(result["status"], "DUE")
        self.assertEqual(result["due_date"], date(2026, 11, 27))
        self.assertEqual(result["action_date"], date(2026, 11, 20))
        self.assertIsNone(
            result["occurrence_number"],
        )         

    def test_active_pm_schedule_uses_highest_priority_target_status(self):

        version = PMPlanVersion.objects.create(
            pm_plan=self.pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.functional_location,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 20),
            effective_from=date(2026, 11, 20),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.ACTIVE,
            activated_at=timezone.now(),
        )

        PMPlanTarget.objects.create(
            pm_plan_version=version,
            functional_location=self.functional_location,
            anchor_date=date(2026, 11, 27),
            next_due_date=date(2026, 11, 27),
            is_active=True,
        )

        results = get_active_pm_schedule_statuses(
            reference_date=date(2026, 11, 28),
        )

        self.assertEqual(len(results), 1)

        result = results[0]

        self.assertEqual(
            result["status"],
            "OVERDUE",
        )

        self.assertEqual(
            result["due_date"],
            date(2026, 11, 27),
        )

        self.assertEqual(
            result["action_date"],
            date(2026, 11, 20),
        )

    def test_multiple_targets_use_highest_status_priority(self):

        reference_date = date(2026, 11, 20)

        version = PMPlanVersion.objects.create(
            pm_plan=self.pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.functional_location,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 18),
            effective_from=date(2026, 11, 18),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.ACTIVE,
            activated_at=timezone.now(),
        )
        fl_upcoming = FunctionalLocation.objects.create(
            site=self.site,
            code="FL-MULTI-UPCOMING",
            name="Multi Target Upcoming",
        )

        fl_due = FunctionalLocation.objects.create(
            site=self.site,
            code="FL-MULTI-DUE",
            name="Multi Target Due",
        )

        fl_overdue = FunctionalLocation.objects.create(
            site=self.site,
            code="FL-MULTI-OVERDUE",
            name="Multi Target Overdue",
        )
        # --------------------------------------------------
        # Functional Locations for three different Targets
        # --------------------------------------------------
       


        # --------------------------------------------------
        # Target 1 → UPCOMING
        # --------------------------------------------------

        PMPlanTarget.objects.create(
            pm_plan_version=version,
            functional_location=fl_upcoming,
            anchor_date=date(2026, 11, 27),
            next_due_date=date(2026, 11, 27),
            is_active=True,
        )

        # --------------------------------------------------
        # Target 2 → DUE
        # --------------------------------------------------

        PMPlanTarget.objects.create(
            pm_plan_version=version,
            functional_location=fl_due,
            anchor_date=date(2026, 11, 20),
            next_due_date=date(2026, 11, 20),
            is_active=True,
        )

        # --------------------------------------------------
        # Target 3 → OVERDUE
        # --------------------------------------------------

        PMPlanTarget.objects.create(
            pm_plan_version=version,
            functional_location=fl_overdue,
            anchor_date=date(2026, 11, 18),
            next_due_date=date(2026, 11, 18),
            is_active=True,
        )

        results = get_active_pm_schedule_statuses(
            reference_date=reference_date,
        )

        self.assertEqual(len(results), 1)

        result = results[0]

        self.assertEqual(
            result["pm_plan"],
            self.pm_plan,
        )

        self.assertEqual(
            result["version"],
            version,
        )

        # OVERDUE > DUE > UPCOMING
        self.assertEqual(
            result["status"],
            "OVERDUE",
        )

        self.assertEqual(
            result["due_date"],
            date(2026, 11, 18),
        )

        self.assertEqual(
            result["action_date"],
            date(2026, 11, 11),
        )

        self.assertIsNone(
            result["occurrence_number"],
        )

    def test_inactive_target_is_ignored(self):
        version = PMPlanVersion.objects.create(
            pm_plan=self.pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.functional_location,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 18),
            effective_from=date(2026, 11, 18),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.ACTIVE,
            activated_at=timezone.now(),
        )

        active_fl = FunctionalLocation.objects.create(
            site=self.site,
            code="FL-INACTIVE-TEST-001",
            name="Active Target Functional Location",
        )

        inactive_fl = FunctionalLocation.objects.create(
            site=self.site,
            code="FL-INACTIVE-TEST-002",
            name="Inactive Target Functional Location",
        )

        PMPlanTarget.objects.create(
            pm_plan_version=version,
            functional_location=active_fl,
            anchor_date=date(2026, 11, 18),
            next_due_date=date(2026, 11, 18),
            is_active=True,
        )

        PMPlanTarget.objects.create(
            pm_plan_version=version,
            functional_location=inactive_fl,
            anchor_date=date(2026, 11, 10),
            next_due_date=date(2026, 11, 10),
            is_active=False,
        )

        results = get_active_pm_schedule_statuses(
            reference_date=date(2026, 11, 20),
        )

        self.assertEqual(len(results), 1)

        result = results[0]

        self.assertEqual(result["pm_plan"], self.pm_plan)
        self.assertEqual(result["version"], version)

        # Only the active target should affect the result.
        self.assertEqual(result["status"], "OVERDUE")
        self.assertEqual(result["due_date"], date(2026, 11, 18))
        self.assertEqual(result["action_date"], date(2026, 11, 11))

    def test_active_pm_version_without_active_targets_is_ignored(self):

        version = PMPlanVersion.objects.create(
            pm_plan=self.pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.functional_location,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 18),
            effective_from=date(2026, 11, 18),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.ACTIVE,
            activated_at=timezone.now(),
        )

        inactive_fl = FunctionalLocation.objects.create(
            site=self.site,
            code="FL-NO-ACTIVE-001",
            name="Inactive Target Functional Location",
        )

        PMPlanTarget.objects.create(
            pm_plan_version=version,
            functional_location=inactive_fl,
            anchor_date=date(2026, 11, 18),
            next_due_date=date(2026, 11, 18),
            is_active=False,
        )

        results = get_active_pm_schedule_statuses(
            reference_date=date(2026, 11, 20),
        )

        self.assertEqual(len(results), 0)

    def test_inactive_pm_plan_is_ignored(self):

        self.pm_plan.is_active = False
        self.pm_plan.save(update_fields=["is_active"])

        version = PMPlanVersion.objects.create(
            pm_plan=self.pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.functional_location,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 18),
            effective_from=date(2026, 11, 18),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.ACTIVE,
            activated_at=timezone.now(),
        )

        PMPlanTarget.objects.create(
            pm_plan_version=version,
            functional_location=self.functional_location,
            anchor_date=date(2026, 11, 18),
            next_due_date=date(2026, 11, 18),
            is_active=True,
        )

        results = get_active_pm_schedule_statuses(
            reference_date=date(2026, 11, 20),
        )

        self.assertEqual(len(results), 0)


    def test_inactive_pm_plan_version_is_ignored(self):

        version = PMPlanVersion.objects.create(
            pm_plan=self.pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.functional_location,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 18),
            effective_from=date(2026, 11, 18),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.SUPERSEDED,
            activated_at=None,
        )

        PMPlanTarget.objects.create(
            pm_plan_version=version,
            functional_location=self.functional_location,
            anchor_date=date(2026, 11, 18),
            next_due_date=date(2026, 11, 18),
            is_active=True,
        )

        results = get_active_pm_schedule_statuses(
            reference_date=date(2026, 11, 20),
        )

        self.assertEqual(len(results), 0)


    def test_active_pm_plan_with_multiple_versions_returns_only_active_version(self):

        inactive_version = PMPlanVersion.objects.create(
            pm_plan=self.pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.functional_location,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 18),
            effective_from=date(2026, 11, 18),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.SUPERSEDED,
            activated_at=None,
        )

        active_version = PMPlanVersion.objects.create(
            pm_plan=self.pm_plan,
            version_number=2,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.functional_location,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 20),
            effective_from=date(2026, 11, 20),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.ACTIVE,
            activated_at=timezone.now(),
        )

        PMPlanTarget.objects.create(
            pm_plan_version=inactive_version,
            functional_location=self.functional_location,
            anchor_date=date(2026, 11, 18),
            next_due_date=date(2026, 11, 18),
            is_active=True,
        )

        fl_active = FunctionalLocation.objects.create(
            site=self.site,
            code="FL-ACTIVE-V2",
            name="Active Version Functional Location",
        )

        PMPlanTarget.objects.create(
            pm_plan_version=active_version,
            functional_location=fl_active,
            anchor_date=date(2026, 11, 20),
            next_due_date=date(2026, 11, 20),
            is_active=True,
        )

        results = get_active_pm_schedule_statuses(
            reference_date=date(2026, 11, 20),
        )

        self.assertEqual(len(results), 1)

        result = results[0]

        self.assertEqual(result["pm_plan"], self.pm_plan)
        self.assertEqual(result["version"], active_version)
        self.assertEqual(result["status"], "DUE")
        self.assertEqual(result["due_date"], date(2026, 11, 20))
        self.assertEqual(result["action_date"], date(2026, 11, 13))


    def test_multiple_active_pm_plans_are_all_returned(self):

        second_pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-DB-TEST-002",
            name="Second Database Schedule Test",
        )

        second_version = PMPlanVersion.objects.create(
            pm_plan=second_pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.functional_location,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 25),
            effective_from=date(2026, 11, 25),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.ACTIVE,
            activated_at=timezone.now(),
        )

        PMPlanTarget.objects.create(
            pm_plan_version=second_version,
            functional_location=self.functional_location,
            anchor_date=date(2026, 11, 28),
            next_due_date=date(2026, 11, 28),
            is_active=True,
        )

        first_version = PMPlanVersion.objects.create(
            pm_plan=self.pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.functional_location,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 18),
            effective_from=date(2026, 11, 18),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.ACTIVE,
            activated_at=timezone.now(),
        )

        fl_first = FunctionalLocation.objects.create(
            site=self.site,
            code="FL-MULTI-PLAN-001",
            name="First PM Plan Functional Location",
        )

        PMPlanTarget.objects.create(
            pm_plan_version=first_version,
            functional_location=fl_first,
            anchor_date=date(2026, 11, 18),
            next_due_date=date(2026, 11, 18),
            is_active=True,
        )

        results = get_active_pm_schedule_statuses(
            reference_date=date(2026, 11, 20),
        )

        self.assertEqual(len(results), 2)

        result_by_code = {
            result["pm_plan"].code: result
            for result in results
        }

        self.assertIn("PM-DB-TEST-001", result_by_code)
        self.assertIn("PM-DB-TEST-002", result_by_code)

        first_result = result_by_code["PM-DB-TEST-001"]
        self.assertEqual(first_result["status"], "OVERDUE")
        self.assertEqual(first_result["due_date"], date(2026, 11, 18))
        self.assertEqual(first_result["action_date"], date(2026, 11, 11))

        second_result = result_by_code["PM-DB-TEST-002"]
        self.assertEqual(second_result["status"], "UPCOMING")
        self.assertEqual(second_result["due_date"], date(2026, 11, 28))
        self.assertEqual(second_result["action_date"], date(2026, 11, 21))

    def test_on_hold_pm_plan_version_is_ignored(self):

        version = PMPlanVersion.objects.create(
            pm_plan=self.pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.functional_location,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 18),
            effective_from=date(2026, 11, 18),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.ON_HOLD,
            activated_at=None,
        )

        PMPlanTarget.objects.create(
            pm_plan_version=version,
            functional_location=self.functional_location,
            anchor_date=date(2026, 11, 18),
            next_due_date=date(2026, 11, 18),
            is_active=True,
        )

        results = get_active_pm_schedule_statuses(
            reference_date=date(2026, 11, 20),
        )

        self.assertEqual(len(results), 0)


    def test_closed_pm_plan_version_is_ignored(self):

        version = PMPlanVersion.objects.create(
            pm_plan=self.pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.functional_location,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 18),
            effective_from=date(2026, 11, 18),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.CLOSED,
            activated_at=None,
        )

        PMPlanTarget.objects.create(
            pm_plan_version=version,
            functional_location=self.functional_location,
            anchor_date=date(2026, 11, 18),
            next_due_date=date(2026, 11, 18),
            is_active=True,
        )

        results = get_active_pm_schedule_statuses(
            reference_date=date(2026, 11, 20),
        )

        self.assertEqual(len(results), 0)   


    def test_multiple_targets_same_status_choose_later_due_date(self):
        reference_date = date(2026, 11, 22)

        version = PMPlanVersion.objects.create(
            pm_plan=self.pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.functional_location,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 20),
            effective_from=date(2026, 11, 20),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.ACTIVE,
            activated_at=timezone.now(),
        )

        fl_due_earlier = FunctionalLocation.objects.create(
            site=self.site,
            code="FL-TIE-DUE-EARLIER",
            name="Tie Due Earlier",
        )

        fl_due_later = FunctionalLocation.objects.create(
            site=self.site,
            code="FL-TIE-DUE-LATER",
            name="Tie Due Later",
        )

        PMPlanTarget.objects.create(
            pm_plan_version=version,
            functional_location=fl_due_earlier,
            anchor_date=date(2026, 11, 25),
            next_due_date=date(2026, 11, 25),
            is_active=True,
        )

        PMPlanTarget.objects.create(
            pm_plan_version=version,
            functional_location=fl_due_later,
            anchor_date=date(2026, 11, 28),
            next_due_date=date(2026, 11, 28),
            is_active=True,
        )

        results = get_active_pm_schedule_statuses(
            reference_date=reference_date,
        )

        self.assertEqual(len(results), 1)

        result = results[0]

        self.assertEqual(
            result["status"],
            "DUE",
        )

        self.assertEqual(
            result["due_date"],
            date(2026, 11, 28),
        )

        self.assertEqual(
            result["action_date"],
            date(2026, 11, 21),
        )    

class PMPlanListViewTests(TestCase):

    def setUp(self):

        self.user = User.objects.create(
            username="pm_list_test_user",
        )

        self.organization = Organization.objects.create(
            code="LIST-TEST-ORG",
            name="List Test Organization",
        )

        self.site = Site.objects.create(
            organization=self.organization,
            code="LIST-TEST-SITE",
            name="List Test Site",
        )

        self.functional_location = FunctionalLocation.objects.create(
            site=self.site,
            code="FL-LIST-TEST-001",
            name="List Test Functional Location",
        )

        self.job_plan = JobPlan.objects.create(
            site=self.site,
            code="JP-LIST-TEST-001",
            name="List Test Job Plan",
        )

        self.job_plan_revision = JobPlanRevision.objects.create(
            job_plan=self.job_plan,
            revision_number=1,
            status=JobPlanRevision.Status.APPROVED,
            effective_from=date(2026, 11, 1),
            created_by=self.user,
            approved_by=self.user,
            approved_at=timezone.now(),
        )

        self.pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-LIST-TEST-001",
            name="PM List Test Plan",
        )

        PMPlanVersion.objects.create(
            pm_plan=self.pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.functional_location,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 18),
            effective_from=date(2026, 11, 18),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.ACTIVE,
            activated_at=timezone.now(),
        )

    def test_pm_plan_list_shows_schedule_status(self):

        url = reverse(
            "preventive_maintenance:pm_plan_list",
        )

        response = self.client.get(url)

        self.assertEqual(
            response.status_code,
            200,
        )

        self.assertContains(
            response,
            "PM-LIST-TEST-001",
        )

        self.assertContains(
            response,
            "OVERDUE",
        )

        self.assertContains(
            response,
            "Due:",
        )        