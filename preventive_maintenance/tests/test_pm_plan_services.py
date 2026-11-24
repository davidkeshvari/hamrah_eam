from datetime import date, datetime, timedelta
from unittest.mock import patch
from django.core.exceptions import ValidationError
from django.test import TestCase
from identity.models import User
from organization.models import Organization, Site
from preventive_maintenance.services import (
    activate_pm_plan_version,
    complete_pm_occurrence,
    create_next_pm_plan_version,
    create_pm_occurrence,
    create_pm_occurrence_work_order,
    create_pm_plan_target,
    create_pm_plan_version,
    create_pm_plan_with_first_version,
    generate_due_pm_occurrences,
    put_pm_plan_version_on_hold,
    resume_pm_plan_version,
    _add_months,
    _add_years,
)
from preventive_maintenance.models import (
    JobPlan,
    JobPlanRevision,
    JobPlanTask,
    PMOccurrence,
    PMPlan,
    PMPlanVersion,
    PMPlanTarget,
)
from work_orders.models import WorkOrder
from maintenance.models import WorkOrderTask    
from assets.models import (
    Equipment,
    EquipmentClass,
    EquipmentType,
    FunctionalLocation,
)
from django.utils import timezone



class PMPlanServiceTests(TestCase):

    def setUp(self):

        self.user = User.objects.create(
            username="pm_service_test_user",
        )

        self.organization = Organization.objects.create(
            code="SERVICE-TEST-ORG",
            name="Service Test Organization",
        )

        self.site = Site.objects.create(
            organization=self.organization,
            code="SERVICE-TEST-SITE",
            name="Service Test Site",
        )
        self.functional_location = FunctionalLocation.objects.create(
            site=self.site,
            code="FL-SERVICE-TEST-001",
            name="Service Test Functional Location",
        )
        self.job_plan = JobPlan.objects.create(
            site=self.site,
            code="JP-SERVICE-TEST-001",
            name="Service Test Job Plan",
        )

        self.job_plan_revision = JobPlanRevision.objects.create(
            job_plan=self.job_plan,
            revision_number=1,
            status=JobPlanRevision.Status.APPROVED,
            effective_from=date(2026, 11, 1),
            created_by=self.user,
            approved_by=self.user,
        )

    def test_create_pm_plan_with_first_version(self):

        pm_plan, version = create_pm_plan_with_first_version(
            site=self.site,
            code="PM-SERVICE-001",
            name="Service Test PM Plan",
            job_plan_revision=self.job_plan_revision,
            functional_location=self.functional_location,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 20),
            lead_time_days=7,
        )

        self.assertIsNotNone(pm_plan)
        self.assertIsNotNone(version)

        self.assertEqual(
            pm_plan.code,
            "PM-SERVICE-001",
        )

        self.assertEqual(
            pm_plan.name,
            "Service Test PM Plan",
        )

        self.assertEqual(
            version.pm_plan,
            pm_plan,
        )

        self.assertEqual(
            version.version_number,
            1,
        )

        self.assertEqual(
            version.status,
            PMPlanVersion.Status.DRAFT,
        )

        self.assertEqual(
            version.frequency_value,
            1,
        )

        self.assertEqual(
            version.frequency_unit,
            PMPlanVersion.FrequencyUnit.MONTH,
        )

        self.assertEqual(
            version.start_date,
            date(2026, 11, 20),
        )

        self.assertEqual(
            version.lead_time_days,
            7,
        )

    def test_create_pm_plan_with_first_version_is_atomic(self):

        with self.assertRaises(ValidationError):

            create_pm_plan_with_first_version(
                site=self.site,
                code="PM-SERVICE-002",
                name="Invalid PM Plan",
                job_plan_revision=self.job_plan_revision,
                functional_location=self.functional_location,
                frequency_value=0,
                frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
                start_date=date(2026, 11, 20),
            )

        self.assertFalse(
            PMPlan.objects.filter(
                code="PM-SERVICE-002",
            ).exists()
        )

    def test_create_next_pm_plan_version(self):

        pm_plan, first_version = (
            create_pm_plan_with_first_version(
                site=self.site,
                code="PM-SERVICE-003",
                name="Version Test PM Plan",
                job_plan_revision=self.job_plan_revision,
                functional_location=self.functional_location,
                frequency_value=1,
                frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
                start_date=date(2026, 11, 20),
                lead_time_days=7,
            )
        )
        activate_pm_plan_version(
            pm_plan_version=first_version,
            activated_by=self.user,
        )

        second_version = create_next_pm_plan_version(
            pm_plan=pm_plan,
        )

        self.assertEqual(
            second_version.pm_plan,
            pm_plan,
        )

        self.assertEqual(
            second_version.version_number,
            2,
        )

        self.assertEqual(
            second_version.status,
            PMPlanVersion.Status.DRAFT,
        )

        self.assertEqual(
            second_version.job_plan_revision,
            first_version.job_plan_revision,
        )

        self.assertEqual(
            second_version.frequency_value,
            first_version.frequency_value,
        )

        self.assertEqual(
            second_version.frequency_unit,
            first_version.frequency_unit,
        )

        self.assertEqual(
            second_version.start_date,
            first_version.start_date,
        )

        self.assertEqual(
            second_version.lead_time_days,
            first_version.lead_time_days,
        )

    def test_create_next_pm_plan_version_rejects_existing_draft(self):

        pm_plan, first_version = (
            create_pm_plan_with_first_version(
                site=self.site,
                code="PM-SERVICE-004",
                name="Existing Draft Test",
                job_plan_revision=self.job_plan_revision,
                functional_location=self.functional_location,
                frequency_value=1,
                frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
                start_date=date(2026, 11, 20),
            )
        )

        with self.assertRaises(ValidationError):

            create_next_pm_plan_version(
                pm_plan=pm_plan,
            )

        self.assertEqual(
            PMPlanVersion.objects.filter(
                pm_plan=pm_plan,
                status=PMPlanVersion.Status.DRAFT,
            ).count(),
            1,
        )

    def test_create_next_pm_plan_version_rejects_pm_plan_without_versions(self):

        pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-SERVICE-005",
            name="No Version PM Plan",
        )

        with self.assertRaises(ValidationError):

            create_next_pm_plan_version(
                pm_plan=pm_plan,
            )

    def test_create_pm_plan_version_creates_next_version_number(self):

        pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-SERVICE-006",
            name="Create Version Test",
        )

        version = create_pm_plan_version(
            pm_plan=pm_plan,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.functional_location,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 20),
            lead_time_days=5,
        )

        self.assertEqual(
            version.pm_plan,
            pm_plan,
        )

        self.assertEqual(
            version.version_number,
            1,
        )

        self.assertEqual(
            version.status,
            PMPlanVersion.Status.DRAFT,
        )

    def test_create_pm_plan_version_rejects_second_draft(self):

        pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-SERVICE-007",
            name="Second Draft Test",
        )

        create_pm_plan_version(
            pm_plan=pm_plan,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.functional_location,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 20),
        )

        with self.assertRaises(ValidationError):

            create_pm_plan_version(
                pm_plan=pm_plan,
                job_plan_revision=self.job_plan_revision,
                functional_location=self.functional_location,
                frequency_value=1,
                frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
                start_date=date(2026, 11, 20),
            )

    def test_activate_pm_plan_version_changes_status_to_active(self):

        pm_plan, version = create_pm_plan_with_first_version(
            site=self.site,
            code="PM-ACTIVATE-001",
            name="Activate Test PM Plan",
            job_plan_revision=self.job_plan_revision,
            functional_location=self.functional_location,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 20),
            lead_time_days=7,
        )

        activated_version = activate_pm_plan_version(
            pm_plan_version=version,
            activated_by=self.user,
        )

        self.assertEqual(
            activated_version.status,
            PMPlanVersion.Status.ACTIVE,
        )

        self.assertIsNotNone(
            activated_version.activated_at,
        )

        self.assertEqual(
            activated_version.effective_from,
            timezone.localdate(),
        )

        self.assertIsNone(
            activated_version.effective_to,
        )


    def test_activate_pm_plan_version_sets_default_effective_from(self):

        pm_plan, version = create_pm_plan_with_first_version(
            site=self.site,
            code="PM-ACTIVATE-002",
            name="Default Effective From Test",
            job_plan_revision=self.job_plan_revision,
            functional_location=self.functional_location,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 20),
            lead_time_days=7,
        )

        activated_version = activate_pm_plan_version(
            pm_plan_version=version,
            activated_by=self.user,
        )

        self.assertEqual(
            activated_version.effective_from,
            timezone.localdate(),
        )


    def test_activate_pm_plan_version_supersedes_previous_active_version(self):

        pm_plan, first_version = create_pm_plan_with_first_version(
            site=self.site,
            code="PM-ACTIVATE-003",
            name="Supersede Test PM Plan",
            job_plan_revision=self.job_plan_revision,
            functional_location=self.functional_location,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 1),
            lead_time_days=7,
        )

        activate_pm_plan_version(
            pm_plan_version=first_version,
            effective_from=date(2026, 11, 19),
            activated_by=self.user,
        )

        second_version = create_next_pm_plan_version(
            pm_plan=pm_plan,
        )

        activated_second_version = activate_pm_plan_version(
            pm_plan_version=second_version,
            effective_from=date(2026, 11, 20),
            activated_by=self.user,
        )

        first_version.refresh_from_db()

        self.assertEqual(
            activated_second_version.status,
            PMPlanVersion.Status.ACTIVE,
        )

        self.assertEqual(
            first_version.status,
            PMPlanVersion.Status.SUPERSEDED,
        )

        self.assertEqual(
            first_version.effective_to,
            date(2026, 11, 19),
        )

        self.assertEqual(
            activated_second_version.effective_from,
            date(2026, 11, 20),
        )

        self.assertIsNone(
            activated_second_version.effective_to,
        )


    def test_activate_pm_plan_version_same_effective_date_sets_previous_effective_to_same_date(self):

        pm_plan, first_version = create_pm_plan_with_first_version(
            site=self.site,
            code="PM-ACTIVATE-004",
            name="Same Date Supersede Test",
            job_plan_revision=self.job_plan_revision,
            functional_location=self.functional_location,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 1),
            lead_time_days=7,
        )

        activate_pm_plan_version(
            pm_plan_version=first_version,
            effective_from=date(2026, 11, 20),
            activated_by=self.user,
        )

        second_version = create_next_pm_plan_version(
            pm_plan=pm_plan,
        )

        activate_pm_plan_version(
            pm_plan_version=second_version,
            effective_from=date(2026, 11, 20),
            activated_by=self.user,
        )

        first_version.refresh_from_db()

        self.assertEqual(
            first_version.status,
            PMPlanVersion.Status.SUPERSEDED,
        )

        self.assertEqual(
            first_version.effective_to,
            date(2026, 11, 20),
        )


    def test_activate_pm_plan_version_rejects_future_effective_from(self):

        pm_plan, version = create_pm_plan_with_first_version(
            site=self.site,
            code="PM-ACTIVATE-005",
            name="Future Effective Date Test",
            job_plan_revision=self.job_plan_revision,
            functional_location=self.functional_location,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 20),
            lead_time_days=7,
        )

        with self.assertRaises(ValidationError):
            future_date = timezone.localdate() + timedelta(days=1)
            activate_pm_plan_version(
                pm_plan_version=version,
                effective_from=future_date,
                activated_by=self.user,
            )

        version.refresh_from_db()

        self.assertEqual(
            version.status,
            PMPlanVersion.Status.DRAFT,
        )

        self.assertIsNone(
            version.effective_from,
        )


    def test_activate_pm_plan_version_rejects_non_draft_version(self):

        pm_plan, version = create_pm_plan_with_first_version(
            site=self.site,
            code="PM-ACTIVATE-006",
            name="Non Draft Activation Test",
            job_plan_revision=self.job_plan_revision,
            functional_location=self.functional_location,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 20),
            lead_time_days=7,
        )

        activate_pm_plan_version(
            pm_plan_version=version,
            activated_by=self.user,
        )

        version.refresh_from_db()

        with self.assertRaises(ValidationError):

            activate_pm_plan_version(
                pm_plan_version=version,
                activated_by=self.user,
            )

        version.refresh_from_db()

        self.assertEqual(
            version.status,
            PMPlanVersion.Status.ACTIVE,
        )    

    def _create_active_pm_version(
        self,
        code="PM-TARGET-001",
        start_date=date(2026, 11, 20),
    ):

        pm_plan, version = create_pm_plan_with_first_version(
            site=self.site,
            code=code,
            name="Target Test PM Plan",
            job_plan_revision=self.job_plan_revision,
            functional_location=self.functional_location,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=start_date,
            lead_time_days=7,
        )

        activate_pm_plan_version(
            pm_plan_version=version,
            effective_from=start_date,
            activated_by=self.user,
        )

        version.refresh_from_db()

        return pm_plan, version   

    def test_create_pm_plan_target_with_functional_location(self):

        pm_plan, version = self._create_active_pm_version(
            code="PM-TARGET-001",
        )

        target = create_pm_plan_target(
            pm_plan_version=version,
            functional_location=self.functional_location,
            anchor_date=date(2026, 11, 20),
            is_active=True,
        )

        self.assertIsNotNone(target)

        self.assertEqual(
            target.pm_plan_version,
            version,
        )

        self.assertEqual(
            target.functional_location,
            self.functional_location,
        )

        self.assertIsNone(
            target.equipment,
        )

        self.assertEqual(
            target.anchor_date,
            date(2026, 11, 20),
        )

        self.assertEqual(
            target.next_due_date,
            date(2026, 11, 20),
        )

        self.assertTrue(
            target.is_active,
        )


    def test_create_pm_plan_target_uses_anchor_date_as_default_next_due_date(self):

        pm_plan, version = self._create_active_pm_version(
            code="PM-TARGET-002",
        )

        target = create_pm_plan_target(
            pm_plan_version=version,
            functional_location=self.functional_location,
            anchor_date=date(2026, 12, 1),
        )

        self.assertEqual(
            target.anchor_date,
            date(2026, 12, 1),
        )

        self.assertEqual(
            target.next_due_date,
            date(2026, 12, 1),
        )


    def test_create_pm_plan_target_accepts_explicit_next_due_date(self):

        pm_plan, version = self._create_active_pm_version(
            code="PM-TARGET-003",
        )

        target = create_pm_plan_target(
            pm_plan_version=version,
            functional_location=self.functional_location,
            anchor_date=date(2026, 11, 20),
            next_due_date=date(2026, 12, 15),
            is_active=True,
        )

        self.assertEqual(
            target.anchor_date,
            date(2026, 11, 20),
        )

        self.assertEqual(
            target.next_due_date,
            date(2026, 12, 15),
        )


    def test_create_pm_plan_target_requires_exactly_one_asset(self):

        pm_plan, version = self._create_active_pm_version(
            code="PM-TARGET-004",
        )

        with self.assertRaises(ValidationError):

            create_pm_plan_target(
                pm_plan_version=version,
                anchor_date=date(2026, 11, 20),
                is_active=True,
            )    

    def test_create_pm_occurrence_for_active_version(self):

        pm_plan, version = self._create_active_pm_version(
            code="PM-OCC-001",
        )

        target = create_pm_plan_target(
            pm_plan_version=version,
            functional_location=self.functional_location,
            anchor_date=date(2026, 11, 20),
            next_due_date=date(2026, 12, 20),
            is_active=True,
        )

        occurrence = create_pm_occurrence(
            pm_plan_target=target,
            due_date=date(2026, 12, 20),
        )

        self.assertIsNotNone(occurrence)

        self.assertEqual(
            occurrence.pm_plan_target,
            target,
        )

        self.assertEqual(
            occurrence.due_date,
            date(2026, 12, 20),
        )

        self.assertEqual(
            occurrence.status,
            PMOccurrence.Status.PLANNED,
        )


    def test_create_pm_occurrence_inherits_job_plan_revision(self):

        pm_plan, version = self._create_active_pm_version(
            code="PM-OCC-002",
        )

        target = create_pm_plan_target(
            pm_plan_version=version,
            functional_location=self.functional_location,
            anchor_date=date(2026, 11, 20),
            next_due_date=date(2026, 12, 20),
            is_active=True,
        )

        occurrence = create_pm_occurrence(
            pm_plan_target=target,
            due_date=date(2026, 12, 20),
        )

        self.assertEqual(
            occurrence.job_plan_revision,
            self.job_plan_revision,
        )


    def test_create_pm_occurrence_rejects_duplicate_due_date(self):

        pm_plan, version = self._create_active_pm_version(
            code="PM-OCC-003",
        )

        target = create_pm_plan_target(
            pm_plan_version=version,
            functional_location=self.functional_location,
            anchor_date=date(2026, 11, 20),
            next_due_date=date(2026, 12, 20),
            is_active=True,
        )

        create_pm_occurrence(
            pm_plan_target=target,
            due_date=date(2026, 12, 20),
        )

        with self.assertRaises(ValidationError):

            create_pm_occurrence(
                pm_plan_target=target,
                due_date=date(2026, 12, 20),
            )


    def test_create_pm_occurrence_rejects_non_active_version(self):

        pm_plan, version = create_pm_plan_with_first_version(
            site=self.site,
            code="PM-OCC-004",
            name="Inactive Occurrence Test",
            job_plan_revision=self.job_plan_revision,
            functional_location=self.functional_location,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 20),
            lead_time_days=7,
        )

        target = create_pm_plan_target(
            pm_plan_version=version,
            functional_location=self.functional_location,
            anchor_date=date(2026, 11, 20),
            next_due_date=date(2026, 12, 20),
            is_active=True,
        )

        with self.assertRaises(ValidationError):

            create_pm_occurrence(
                pm_plan_target=target,
                due_date=date(2026, 12, 20),
            )


    def test_create_pm_occurrence_allows_different_due_dates(self):

        pm_plan, version = self._create_active_pm_version(
            code="PM-OCC-005",
        )

        target = create_pm_plan_target(
            pm_plan_version=version,
            functional_location=self.functional_location,
            anchor_date=date(2026, 11, 20),
            next_due_date=date(2026, 12, 20),
            is_active=True,
        )

        first_occurrence = create_pm_occurrence(
            pm_plan_target=target,
            due_date=date(2026, 12, 20),
        )

        second_occurrence = create_pm_occurrence(
            pm_plan_target=target,
            due_date=date(2027, 1, 20),
        )

        self.assertNotEqual(
            first_occurrence.pk,
            second_occurrence.pk,
        )

        self.assertEqual(
            first_occurrence.due_date,
            date(2026, 12, 20),
        )

        self.assertEqual(
            second_occurrence.due_date,
            date(2027, 1, 20),
        )            

    def _create_planned_occurrence(
        self,
        code="PM-WO-001",
        due_date=date(2026, 12, 20),
    ):

        pm_plan, version = self._create_active_pm_version(
            code=code,
        )

        target = create_pm_plan_target(
            pm_plan_version=version,
            functional_location=self.functional_location,
            anchor_date=date(2026, 11, 20),
            next_due_date=due_date,
            is_active=True,
        )

        occurrence = create_pm_occurrence(
            pm_plan_target=target,
            due_date=due_date,
        )

        return pm_plan, version, target, occurrence     

    def test_create_pm_occurrence_work_order_creates_work_order(self):
        pm_plan, version, target, occurrence = self._create_planned_occurrence(
            code="PM-WO-001"
        )

        locked_occurrence, work_order = create_pm_occurrence_work_order(
            occurrence=occurrence,
            created_by=self.user,
        )

        self.assertIsNotNone(work_order)
        self.assertEqual(locked_occurrence.pk, occurrence.pk)

        occurrence.refresh_from_db()

        self.assertEqual(occurrence.work_order_id, work_order.pk)
        self.assertEqual(
            occurrence.status,
            PMOccurrence.Status.WORK_ORDER_CREATED,
        )

        self.assertEqual(work_order.site, self.site)
        self.assertEqual(
            work_order.functional_location,
            self.functional_location,
        )
        self.assertEqual(
            work_order.work_type,
            WorkOrder.WorkType.PREVENTIVE,
        )


    def test_create_pm_occurrence_work_order_sets_occurrence_status(self):

        pm_plan, version, target, occurrence = (
            self._create_planned_occurrence(
                code="PM-WO-002",
            )
        )

        create_pm_occurrence_work_order(
            occurrence=occurrence,
            created_by=self.user,
        )

        occurrence.refresh_from_db()

        self.assertEqual(
            occurrence.status,
            PMOccurrence.Status.WORK_ORDER_CREATED,
        )

        self.assertIsNotNone(
            occurrence.work_order,
        )


    def test_create_pm_occurrence_work_order_uses_job_plan_tasks(self):
        pm_plan, version, target, occurrence = self._create_planned_occurrence(
            code="PM-WO-TASK-001"
        )

        JobPlanTask.objects.create(
            revision=self.job_plan_revision,
            sequence=1,
            title="Inspect pump",
            description="Inspect pump condition",
            planned_duration_minutes=30,
            is_mandatory=True,
        )

        JobPlanTask.objects.create(
            revision=self.job_plan_revision,
            sequence=2,
            title="Check lubrication",
            description="Check lubrication",
            planned_duration_minutes=20,
            is_mandatory=True,
        )

        locked_occurrence, work_order = create_pm_occurrence_work_order(
            occurrence=occurrence,
            created_by=self.user,
        )

        tasks = WorkOrderTask.objects.filter(
            work_order=work_order,
        ).order_by("sequence")

        self.assertEqual(tasks.count(), 2)

        self.assertEqual(tasks[0].sequence, 1)
        self.assertEqual(tasks[0].title, "Inspect pump")
        self.assertEqual(
            tasks[0].planned_duration_minutes,
            30,
        )

        self.assertEqual(tasks[1].sequence, 2)
        self.assertEqual(tasks[1].title, "Check lubrication")
        self.assertEqual(
            tasks[1].planned_duration_minutes,
            20,
        )


    def test_create_pm_occurrence_work_order_copies_asset_context(self):
        pm_plan, version, target, occurrence = self._create_planned_occurrence(
            code="PM-WO-ASSET-001"
        )

        locked_occurrence, work_order = create_pm_occurrence_work_order(
            occurrence=occurrence,
            created_by=self.user,
        )

        self.assertEqual(
            work_order.functional_location,
            target.functional_location,
        )
        self.assertEqual(
            work_order.equipment,
            target.equipment,
        )


    def test_create_pm_occurrence_work_order_rejects_second_work_order(self):

        pm_plan, version, target, occurrence = (
            self._create_planned_occurrence(
                code="PM-WO-005",
            )
        )

        create_pm_occurrence_work_order(
            occurrence=occurrence,
            created_by=self.user,
        )

        with self.assertRaises(ValidationError):

            create_pm_occurrence_work_order(
                occurrence=occurrence,
                created_by=self.user,
            )

        occurrence.refresh_from_db()

        self.assertIsNotNone(
            occurrence.work_order,
        )

        self.assertEqual(
            occurrence.status,
            PMOccurrence.Status.WORK_ORDER_CREATED,
        )


    def test_create_pm_occurrence_work_order_rejects_non_planned_occurrence(self):

        pm_plan, version, target, occurrence = (
            self._create_planned_occurrence(
                code="PM-WO-006",
            )
        )

        create_pm_occurrence_work_order(
            occurrence=occurrence,
            created_by=self.user,
        )

        occurrence.refresh_from_db()

        with self.assertRaises(ValidationError):

            create_pm_occurrence_work_order(
                occurrence=occurrence,
                created_by=self.user,
            )    

    def _create_work_order_created_occurrence(
        self,
        code="PM-COMPLETE-001",
        due_date=date(2026, 12, 20),
        ):
        pm_plan, version, target, occurrence = (
            self._create_planned_occurrence(
                code=code,
                due_date=due_date,
            )
        )

        locked_occurrence, work_order = (
            create_pm_occurrence_work_order(
                occurrence=occurrence,
                created_by=self.user,
            )
        )

        work_order.status = WorkOrder.Status.COMPLETED
        work_order.save(update_fields=["status", "updated_at"])

        occurrence.refresh_from_db()

        return (
            pm_plan,
            version,
            target,
            occurrence,
            work_order,
        )      
    def test_complete_pm_occurrence_completes_occurrence(self):
        (
            pm_plan,
            version,
            target,
            occurrence,
            work_order,
        ) = self._create_work_order_created_occurrence(
            code="PM-COMPLETE-001",
            due_date=date(2026, 12, 20),
        )

        completed_at = timezone.make_aware(
            datetime(2026, 12, 21, 10, 30)
        )

        result = complete_pm_occurrence(
            occurrence=occurrence,
            completed_at=completed_at,
            completion_note="Maintenance completed successfully.",
        )

        self.assertEqual(result.pk, occurrence.pk)

        occurrence.refresh_from_db()

        self.assertEqual(
            occurrence.status,
            PMOccurrence.Status.COMPLETED,
        )
        self.assertEqual(
            occurrence.completed_at,
            completed_at,
        )
        self.assertEqual(
            occurrence.completion_note,
            "Maintenance completed successfully.",
        )


    def test_complete_pm_occurrence_updates_target_completion_fields(self):
        (
            pm_plan,
            version,
            target,
            occurrence,
            work_order,
        ) = self._create_work_order_created_occurrence(
            code="PM-COMPLETE-002",
            due_date=date(2026, 12, 20),
        )

        completed_at = timezone.make_aware(
            datetime(2026, 12, 21, 10, 30)
        )

        complete_pm_occurrence(
            occurrence=occurrence,
            completed_at=completed_at,
            completion_note="Completed.",
        )

        target.refresh_from_db()

        self.assertEqual(
            target.last_completed_at,
            completed_at,
        )


    def test_complete_pm_occurrence_fixed_schedule_calculates_next_due_from_due_date(
        self,
    ):
        (
            pm_plan,
            version,
            target,
            occurrence,
            work_order,
        ) = self._create_work_order_created_occurrence(
            code="PM-COMPLETE-FIXED-001",
            due_date=date(2026, 12, 20),
        )

        version.schedule_method = (
            PMPlanVersion.ScheduleMethod.FIXED
        )
        version.frequency_value = 1
        version.frequency_unit = (
            PMPlanVersion.FrequencyUnit.MONTH
        )
        version.save(
            update_fields=[
                "schedule_method",
                "frequency_value",
                "frequency_unit",
            ]
        )

        completed_at = timezone.make_aware(
            datetime(2027, 1, 10, 10, 30)
        )

        complete_pm_occurrence(
            occurrence=occurrence,
            completed_at=completed_at,
        )

        target.refresh_from_db()

        self.assertEqual(
            target.next_due_date,
            date(2027, 1, 20),
        )


    def test_complete_pm_occurrence_floating_schedule_calculates_next_due_from_completed_date(
        self,
    ):
        (
            pm_plan,
            version,
            target,
            occurrence,
            work_order,
        ) = self._create_work_order_created_occurrence(
            code="PM-COMPLETE-FLOATING-001",
            due_date=date(2026, 12, 20),
        )

        version.schedule_method = (
            PMPlanVersion.ScheduleMethod.FLOATING
        )
        version.frequency_value = 1
        version.frequency_unit = (
            PMPlanVersion.FrequencyUnit.MONTH
        )
        version.save(
            update_fields=[
                "schedule_method",
                "frequency_value",
                "frequency_unit",
            ]
        )

        completed_at = timezone.make_aware(
            datetime(2027, 1, 10, 10, 30)
        )

        complete_pm_occurrence(
            occurrence=occurrence,
            completed_at=completed_at,
        )

        target.refresh_from_db()

        self.assertEqual(
            target.next_due_date,
            date(2027, 2, 10),
        )


    def test_complete_pm_occurrence_requires_work_order_created_status(
        self,
    ):
        (
            pm_plan,
            version,
            target,
            occurrence,
        ) = self._create_planned_occurrence(
            code="PM-COMPLETE-INVALID-001",
        )

        with self.assertRaises(ValidationError) as context:
            complete_pm_occurrence(
                occurrence=occurrence,
            )

        self.assertIn(
            "status",
            context.exception.message_dict,
        )


    def test_complete_pm_occurrence_requires_completed_work_order(self):
        (
            pm_plan,
            version,
            target,
            occurrence,
            work_order,
        ) = self._create_work_order_created_occurrence(
            code="PM-COMPLETE-INVALID-002",
        )

        work_order.status = WorkOrder.Status.IN_PROGRESS
        work_order.save(
            update_fields=[
                "status",
                "updated_at",
            ]
        )

        with self.assertRaises(ValidationError) as context:
            complete_pm_occurrence(
                occurrence=occurrence,
            )

        self.assertIn(
            "work_order",
            context.exception.message_dict,
        )


    def test_complete_pm_occurrence_requires_active_pm_version(self):
        (
            pm_plan,
            version,
            target,
            occurrence,
            work_order,
        ) = self._create_work_order_created_occurrence(
            code="PM-COMPLETE-INVALID-003",
        )

        version.status = PMPlanVersion.Status.ON_HOLD
        version.save(update_fields=["status"])

        with self.assertRaises(ValidationError) as context:
            complete_pm_occurrence(
                occurrence=occurrence,
            )

        self.assertIn(
            "pm_plan_version",
            context.exception.message_dict,
        )


    def test_complete_pm_occurrence_uses_current_time_when_completed_at_is_none(
        self,
    ):
        (
            pm_plan,
            version,
            target,
            occurrence,
            work_order,
        ) = self._create_work_order_created_occurrence(
            code="PM-COMPLETE-DEFAULT-DATE-001",
        )

        before = timezone.now()

        complete_pm_occurrence(
            occurrence=occurrence,
        )

        after = timezone.now()

        occurrence.refresh_from_db()

        self.assertIsNotNone(
            occurrence.completed_at,
        )
        self.assertGreaterEqual(
            occurrence.completed_at,
            before,
        )
        self.assertLessEqual(
            occurrence.completed_at,
            after,
        )

    


    def test_complete_pm_occurrence_updates_target_next_due_date(
        self,
     ):
        (
            pm_plan,
            version,
            target,
            occurrence,
            work_order,
        ) = self._create_work_order_created_occurrence(
            code="PM-COMPLETE-NEXT-DUE-001",
            due_date=date(2026, 12, 20),
        )

        version.schedule_method = (
            PMPlanVersion.ScheduleMethod.FIXED
        )
        version.frequency_value = 1
        version.frequency_unit = (
            PMPlanVersion.FrequencyUnit.MONTH
        )
        version.save(
            update_fields=[
                "schedule_method",
                "frequency_value",
                "frequency_unit",
            ]
        )

        complete_pm_occurrence(
            occurrence=occurrence,
            completed_at=timezone.make_aware(
                datetime(2026, 12, 25, 9, 0)
            ),
        )

        target.refresh_from_db()

        self.assertEqual(
            target.next_due_date,
            date(2027, 1, 20),
        )


    def test_complete_pm_occurrence_is_idempotency_protected(
        self,
        ):
        (
            pm_plan,
            version,
            target,
            occurrence,
            work_order,
        ) = self._create_work_order_created_occurrence(
            code="PM-COMPLETE-REPEAT-001",
        )

        complete_pm_occurrence(
            occurrence=occurrence,
            completed_at=timezone.make_aware(
                datetime(2026, 12, 21, 10, 0)
            ),
        )

        occurrence.refresh_from_db()

        with self.assertRaises(ValidationError) as context:
            complete_pm_occurrence(
                occurrence=occurrence,
            )

        self.assertIn(
            "status",
            context.exception.message_dict,
        )   

    def test_generate_due_pm_occurrences_creates_due_occurrence(self):
        pm_plan, version = self._create_active_pm_version(
            code="PM-GENERATE-001",
            start_date=date(2026, 11, 20),
        )

        target = create_pm_plan_target(
            pm_plan_version=version,
            functional_location=self.functional_location,
            anchor_date=date(2026, 11, 20),
            next_due_date=date(2026, 11, 20),
            is_active=True,
        )

        result = generate_due_pm_occurrences(
            as_of_date=date(2026, 11, 20),
            horizon_days=0,
        )

        self.assertEqual(len(result), 1)

        occurrence = result[0]

        self.assertEqual(
            occurrence.pm_plan_target_id,
            target.pk,
        )
        self.assertEqual(
            occurrence.due_date,
            date(2026, 11, 20),
        )
        self.assertEqual(
            occurrence.status,
            PMOccurrence.Status.PLANNED,
        )

        self.assertEqual(
            occurrence.job_plan_revision_id,
            version.job_plan_revision_id,
        )


    def test_generate_due_pm_occurrences_creates_occurrence_within_horizon(
        self,
     ):
        pm_plan, version = self._create_active_pm_version(
            code="PM-GENERATE-002",
            start_date=date(2026, 11, 20),
        )

        target = create_pm_plan_target(
            pm_plan_version=version,
            functional_location=self.functional_location,
            anchor_date=date(2026, 11, 20),
            next_due_date=date(2026, 11, 25),
            is_active=True,
        )

        result = generate_due_pm_occurrences(
            as_of_date=date(2026, 11, 20),
            horizon_days=5,
        )

        self.assertEqual(len(result), 1)
        self.assertEqual(
            result[0].pm_plan_target_id,
            target.pk,
        )


    def test_generate_due_pm_occurrences_does_not_create_outside_horizon(
        self,
     ):
        pm_plan, version = self._create_active_pm_version(
            code="PM-GENERATE-003",
            start_date=date(2026, 11, 20),
        )

        target = create_pm_plan_target(
            pm_plan_version=version,
            functional_location=self.functional_location,
            anchor_date=date(2026, 11, 20),
            next_due_date=date(2026, 12, 1),
            is_active=True,
        )

        result = generate_due_pm_occurrences(
            as_of_date=date(2026, 11, 20),
            horizon_days=5,
        )

        self.assertEqual(len(result), 0)

        self.assertFalse(
            PMOccurrence.objects.filter(
                pm_plan_target=target,
                due_date=date(2026, 12, 1),
            ).exists()
        )


    def test_generate_due_pm_occurrences_is_idempotent(self):
        pm_plan, version = self._create_active_pm_version(
            code="PM-GENERATE-004",
            start_date=date(2026, 11, 20),
        )

        target = create_pm_plan_target(
            pm_plan_version=version,
            functional_location=self.functional_location,
            anchor_date=date(2026, 11, 20),
            next_due_date=date(2026, 11, 20),
            is_active=True,
        )

        first_result = generate_due_pm_occurrences(
            as_of_date=date(2026, 11, 20),
            horizon_days=0,
        )

        second_result = generate_due_pm_occurrences(
            as_of_date=date(2026, 11, 20),
            horizon_days=0,
        )

        self.assertEqual(len(first_result), 1)
        self.assertEqual(len(second_result), 0)

        self.assertEqual(
            PMOccurrence.objects.filter(
                pm_plan_target=target,
                due_date=date(2026, 11, 20),
            ).count(),
            1,
        )


    def test_generate_due_pm_occurrences_ignores_inactive_target(self):
        pm_plan, version = self._create_active_pm_version(
            code="PM-GENERATE-005",
            start_date=date(2026, 11, 20),
        )

        target = create_pm_plan_target(
            pm_plan_version=version,
            functional_location=self.functional_location,
            anchor_date=date(2026, 11, 20),
            next_due_date=date(2026, 11, 20),
            is_active=False,
        )

        result = generate_due_pm_occurrences(
            as_of_date=date(2026, 11, 20),
            horizon_days=0,
        )

        self.assertEqual(len(result), 0)

        self.assertFalse(
            PMOccurrence.objects.filter(
                pm_plan_target=target,
            ).exists()
        )


    def test_generate_due_pm_occurrences_ignores_non_active_version(self):
        pm_plan, version = self._create_active_pm_version(
            code="PM-GENERATE-006",
            start_date=date(2026, 11, 20),
        )

        target = create_pm_plan_target(
            pm_plan_version=version,
            functional_location=self.functional_location,
            anchor_date=date(2026, 11, 20),
            next_due_date=date(2026, 11, 20),
            is_active=True,
        )

        version.status = PMPlanVersion.Status.ON_HOLD
        version.save(update_fields=["status"])

        result = generate_due_pm_occurrences(
            as_of_date=date(2026, 11, 20),
            horizon_days=0,
        )

        self.assertEqual(len(result), 0)

        self.assertFalse(
            PMOccurrence.objects.filter(
                pm_plan_target=target,
            ).exists()
        )


    def test_generate_due_pm_occurrences_ignores_inactive_pm_plan(self):
        pm_plan, version = self._create_active_pm_version(
            code="PM-GENERATE-007",
            start_date=date(2026, 11, 20),
        )

        target = create_pm_plan_target(
            pm_plan_version=version,
            functional_location=self.functional_location,
            anchor_date=date(2026, 11, 20),
            next_due_date=date(2026, 11, 20),
            is_active=True,
        )

        pm_plan.is_active = False
        pm_plan.save(update_fields=["is_active"])

        result = generate_due_pm_occurrences(
            as_of_date=date(2026, 11, 20),
            horizon_days=0,
        )

        self.assertEqual(len(result), 0)

        self.assertFalse(
            PMOccurrence.objects.filter(
                pm_plan_target=target,
            ).exists()
        )


    def test_generate_due_pm_occurrences_returns_only_new_occurrences(
        self,
     ):
        pm_plan_1, version_1 = self._create_active_pm_version(
            code="PM-GENERATE-008-A",
            start_date=date(2026, 11, 20),
        )

        target_1 = create_pm_plan_target(
            pm_plan_version=version_1,
            functional_location=self.functional_location,
            anchor_date=date(2026, 11, 20),
            next_due_date=date(2026, 11, 20),
            is_active=True,
        )

        first_result = generate_due_pm_occurrences(
            as_of_date=date(2026, 11, 20),
            horizon_days=0,
        )

        self.assertEqual(len(first_result), 1)
        self.assertEqual(
            first_result[0].pm_plan_target_id,
            target_1.pk,
        )

        # Create another independent active PM plan/target.
        second_functional_location = (
            FunctionalLocation.objects.create(
                site=self.site,
                code="FL-SERVICE-TEST-002",
                name="Service Test Functional Location 002",
            )
        )

        pm_plan_2, version_2 = create_pm_plan_with_first_version(
            site=self.site,
            code="PM-GENERATE-008-B",
            name="Target Test PM Plan 2",
            job_plan_revision=self.job_plan_revision,
            functional_location=second_functional_location,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 20),
            lead_time_days=7,
        )

        activate_pm_plan_version(
            pm_plan_version=version_2,
            effective_from=date(2026, 11, 20),
            activated_by=self.user,
        )

        version_2.refresh_from_db()

        target_2 = create_pm_plan_target(
            pm_plan_version=version_2,
            functional_location=second_functional_location,
            anchor_date=date(2026, 11, 20),
            next_due_date=date(2026, 11, 20),
            is_active=True,
        )

        second_result = generate_due_pm_occurrences(
            as_of_date=date(2026, 11, 20),
            horizon_days=0,
        )

        self.assertEqual(len(second_result), 1)
        self.assertEqual(
            second_result[0].pm_plan_target_id,
            target_2.pk,
        )

        self.assertNotEqual(
            second_result[0].pk,
            first_result[0].pk,
        )


    def test_generate_due_pm_occurrences_rejects_negative_horizon(
        self,
     ):
        with self.assertRaises(ValidationError):
            generate_due_pm_occurrences(
                as_of_date=date(2026, 11, 20),
                horizon_days=-1,
            )


    def test_generate_due_pm_occurrences_rejects_invalid_as_of_date(
        self,
     ):
        with self.assertRaises(ValidationError):
            generate_due_pm_occurrences(
                as_of_date="2026-11-20",
                horizon_days=0,
            )       

    def test_put_pm_plan_version_on_hold_changes_active_to_on_hold(self):
        pm_plan, version = self._create_active_pm_version(
            code="PM-HOLD-001",
            start_date=date(2026, 11, 20),
        )

        original_effective_from = version.effective_from
        original_activated_at = version.activated_at
        original_effective_to = version.effective_to

        result = put_pm_plan_version_on_hold(
            pm_plan_version=version,
        )

        version.refresh_from_db()

        self.assertEqual(result.pk, version.pk)
        self.assertEqual(
            version.status,
            PMPlanVersion.Status.ON_HOLD,
        )
        self.assertEqual(
            version.effective_from,
            original_effective_from,
        )
        self.assertEqual(
            version.activated_at,
            original_activated_at,
        )
        self.assertEqual(
            version.effective_to,
            original_effective_to,
        )


    def test_put_pm_plan_version_on_hold_rejects_non_active_version(
        self,
     ):
        pm_plan, version = create_pm_plan_with_first_version(
            site=self.site,
            code="PM-HOLD-002",
            name="Hold Test PM Plan",
            job_plan_revision=self.job_plan_revision,
            functional_location=self.functional_location,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 20),
            lead_time_days=7,
        )

        with self.assertRaises(ValidationError) as context:
            put_pm_plan_version_on_hold(
                pm_plan_version=version,
            )

        self.assertIn(
            "status",
            context.exception.message_dict,
        )


    def test_put_pm_plan_version_on_hold_does_not_change_configuration(
        self,
        ):
        pm_plan, version = self._create_active_pm_version(
            code="PM-HOLD-003",
            start_date=date(2026, 11, 20),
        )

        original_values = {
            "frequency_value": version.frequency_value,
            "frequency_unit": version.frequency_unit,
            "start_date": version.start_date,
            "lead_time_days": version.lead_time_days,
            "job_plan_revision_id": version.job_plan_revision_id,
            "functional_location_id": version.functional_location_id,
            "schedule_method": version.schedule_method,
            "target_scope": version.target_scope,
            "description": version.description,
        }

        put_pm_plan_version_on_hold(
            pm_plan_version=version,
        )

        version.refresh_from_db()

        self.assertEqual(
            version.frequency_value,
            original_values["frequency_value"],
        )
        self.assertEqual(
            version.frequency_unit,
            original_values["frequency_unit"],
        )
        self.assertEqual(
            version.start_date,
            original_values["start_date"],
        )
        self.assertEqual(
            version.lead_time_days,
            original_values["lead_time_days"],
        )
        self.assertEqual(
            version.job_plan_revision_id,
            original_values["job_plan_revision_id"],
        )
        self.assertEqual(
            version.functional_location_id,
            original_values["functional_location_id"],
        )
        self.assertEqual(
            version.schedule_method,
            original_values["schedule_method"],
        )
        self.assertEqual(
            version.target_scope,
            original_values["target_scope"],
        )
        self.assertEqual(
            version.description,
            original_values["description"],
        )        

    def test_resume_pm_plan_version_changes_on_hold_to_active(self):
        pm_plan, version = self._create_active_pm_version(
            code="PM-RESUME-001",
            start_date=date(2026, 11, 20),
        )

        original_effective_from = version.effective_from

        put_pm_plan_version_on_hold(
            pm_plan_version=version,
        )

        version.refresh_from_db()

        self.assertEqual(
            version.status,
            PMPlanVersion.Status.ON_HOLD,
        )

        result = resume_pm_plan_version(
            pm_plan_version=version,
        )

        version.refresh_from_db()

        self.assertEqual(result.pk, version.pk)
        self.assertEqual(
            version.status,
            PMPlanVersion.Status.ACTIVE,
        )
        self.assertEqual(
            version.effective_from,
            original_effective_from,
        )
        self.assertIsNone(version.effective_to)


    def test_resume_pm_plan_version_rejects_non_on_hold_version(
        self,
    ):
        pm_plan, version = self._create_active_pm_version(
            code="PM-RESUME-002",
            start_date=date(2026, 11, 20),
        )

        with self.assertRaises(ValidationError) as context:
            resume_pm_plan_version(
                pm_plan_version=version,
            )

        self.assertIn(
            "status",
            context.exception.message_dict,
        )


    def test_resume_pm_plan_version_supersedes_existing_active_version(
        self,
    ):
        pm_plan, first_version = self._create_active_pm_version(
            code="PM-RESUME-003",
            start_date=date(2026, 11, 20),
        )

        put_pm_plan_version_on_hold(
            pm_plan_version=first_version,
        )

        second_version = create_next_pm_plan_version(
            pm_plan=pm_plan,
        )

        activate_pm_plan_version(
            pm_plan_version=second_version,
            effective_from=date(2026, 11, 20),
            activated_by=self.user,
        )

        second_version.refresh_from_db()
        first_version.refresh_from_db()

        self.assertEqual(
            second_version.status,
            PMPlanVersion.Status.ACTIVE,
        )
        self.assertEqual(
            first_version.status,
            PMPlanVersion.Status.ON_HOLD,
        )

        resumed_version = resume_pm_plan_version(
            pm_plan_version=first_version,
        )

        first_version.refresh_from_db()
        second_version.refresh_from_db()

        self.assertEqual(
            resumed_version.pk,
            first_version.pk,
        )

        self.assertEqual(
            first_version.status,
            PMPlanVersion.Status.ACTIVE,
        )

        self.assertIsNone(
            first_version.effective_to,
        )

        self.assertEqual(
            second_version.status,
            PMPlanVersion.Status.SUPERSEDED,
        )

        self.assertEqual(
            second_version.effective_to,
            first_version.effective_from,
        )


    def test_resume_pm_plan_version_same_effective_date_supersedes_previous_version(
        self,
    ):
        pm_plan, first_version = self._create_active_pm_version(
            code="PM-RESUME-004",
            start_date=date(2026, 11, 20),
        )

        put_pm_plan_version_on_hold(
            pm_plan_version=first_version,
        )

        second_version = create_next_pm_plan_version(
            pm_plan=pm_plan,
        )

        activate_pm_plan_version(
            pm_plan_version=second_version,
            effective_from=date(2026, 11, 20),
            activated_by=self.user,
        )

        first_version.refresh_from_db()
        second_version.refresh_from_db()

        self.assertEqual(
            second_version.status,
            PMPlanVersion.Status.ACTIVE,
        )

        resumed_version = resume_pm_plan_version(
            pm_plan_version=first_version,
        )

        first_version.refresh_from_db()
        second_version.refresh_from_db()

        self.assertEqual(
            resumed_version.pk,
            first_version.pk,
        )

        self.assertEqual(
            first_version.status,
            PMPlanVersion.Status.ACTIVE,
        )

        self.assertEqual(
            second_version.status,
            PMPlanVersion.Status.SUPERSEDED,
        )

        self.assertEqual(
            second_version.effective_to,
            first_version.effective_from,
        )


    def test_resume_pm_plan_version_rejects_earlier_effective_from(
        self,
    ):
        pm_plan, first_version = self._create_active_pm_version(
            code="PM-RESUME-005",
            start_date=date(2026, 11, 10),
        )

        put_pm_plan_version_on_hold(
            pm_plan_version=first_version,
        )

        second_version = create_next_pm_plan_version(
            pm_plan=pm_plan,
        )

        activate_pm_plan_version(
            pm_plan_version=second_version,
            effective_from=date(2026, 11, 20),
            activated_by=self.user,
        )

        first_version.refresh_from_db()
        second_version.refresh_from_db()

        self.assertEqual(
            first_version.status,
            PMPlanVersion.Status.ON_HOLD,
        )
        self.assertEqual(
            second_version.status,
            PMPlanVersion.Status.ACTIVE,
        )

        with self.assertRaises(ValidationError) as context:
            resume_pm_plan_version(
                pm_plan_version=first_version,
            )

        self.assertIn(
            "effective_from",
            context.exception.message_dict,
        )

        first_version.refresh_from_db()
        second_version.refresh_from_db()

        self.assertEqual(
            first_version.status,
            PMPlanVersion.Status.ON_HOLD,
        )
        self.assertEqual(
            second_version.status,
            PMPlanVersion.Status.ACTIVE,
        )    

    @patch(
        "preventive_maintenance.services.WorkOrderTask.objects.create",
    )
    def test_create_pm_occurrence_work_order_rolls_back_on_task_creation_failure(
        self,
        mock_task_create,
    ):
        pm_plan, version, target, occurrence = (
            self._create_planned_occurrence(
                code="PM-WO-ROLLBACK-001",
                due_date=date(2026, 12, 20),
            )
        )

        JobPlanTask.objects.create(
            revision=self.job_plan_revision,
            sequence=1,
            title="Test PM Task",
            description="Task used to test transaction rollback",
            planned_duration_minutes=30,
            is_mandatory=True,
            safety_notes="",
        )

        mock_task_create.side_effect = RuntimeError(
            "Simulated WorkOrderTask creation failure"
        )

        with self.assertRaises(RuntimeError):
            create_pm_occurrence_work_order(
                occurrence=occurrence,
                created_by=self.user,
            )

        occurrence.refresh_from_db()

        self.assertEqual(
            occurrence.status,
            PMOccurrence.Status.PLANNED,
        )

        self.assertIsNone(
            occurrence.work_order_id,
        )

        self.assertEqual(
            WorkOrder.objects.filter(
                title=f"PM - {pm_plan.name}",
            ).count(),
            0,
        )

        self.assertEqual(
            WorkOrderTask.objects.count(),
            0,
        )

    def test_complete_pm_occurrence_fixed_schedule_supports_day_frequency(
        self,
    ):
        (
            pm_plan,
            version,
            target,
            occurrence,
            work_order,
        ) = self._create_work_order_created_occurrence(
            code="PM-COMPLETE-FIXED-DAY-001",
            due_date=date(2026, 12, 20),
        )

        version.schedule_method = (
            PMPlanVersion.ScheduleMethod.FIXED
        )
        version.frequency_value = 10
        version.frequency_unit = (
            PMPlanVersion.FrequencyUnit.DAY
        )
        version.save(
            update_fields=[
                "schedule_method",
                "frequency_value",
                "frequency_unit",
            ]
        )

        completed_at = timezone.make_aware(
            datetime(2027, 1, 10, 10, 30)
        )

        complete_pm_occurrence(
            occurrence=occurrence,
            completed_at=completed_at,
        )

        target.refresh_from_db()

        self.assertEqual(
            target.next_due_date,
            date(2026, 12, 30),
        )


    def test_complete_pm_occurrence_fixed_schedule_supports_week_frequency(
        self,
    ):
        (
            pm_plan,
            version,
            target,
            occurrence,
            work_order,
        ) = self._create_work_order_created_occurrence(
            code="PM-COMPLETE-FIXED-WEEK-001",
            due_date=date(2026, 12, 20),
        )

        version.schedule_method = (
            PMPlanVersion.ScheduleMethod.FIXED
        )
        version.frequency_value = 2
        version.frequency_unit = (
            PMPlanVersion.FrequencyUnit.WEEK
        )
        version.save(
            update_fields=[
                "schedule_method",
                "frequency_value",
                "frequency_unit",
            ]
        )

        completed_at = timezone.make_aware(
            datetime(2027, 1, 10, 10, 30)
        )

        complete_pm_occurrence(
            occurrence=occurrence,
            completed_at=completed_at,
        )

        target.refresh_from_db()

        self.assertEqual(
            target.next_due_date,
            date(2027, 1, 3),
        )


    def test_complete_pm_occurrence_fixed_schedule_supports_year_frequency(
        self,
    ):
        (
            pm_plan,
            version,
            target,
            occurrence,
            work_order,
        ) = self._create_work_order_created_occurrence(
            code="PM-COMPLETE-FIXED-YEAR-001",
            due_date=date(2026, 12, 20),
        )

        version.schedule_method = (
            PMPlanVersion.ScheduleMethod.FIXED
        )
        version.frequency_value = 1
        version.frequency_unit = (
            PMPlanVersion.FrequencyUnit.YEAR
        )
        version.save(
            update_fields=[
                "schedule_method",
                "frequency_value",
                "frequency_unit",
            ]
        )

        completed_at = timezone.make_aware(
            datetime(2027, 1, 10, 10, 30)
        )

        complete_pm_occurrence(
            occurrence=occurrence,
            completed_at=completed_at,
        )

        target.refresh_from_db()

        self.assertEqual(
            target.next_due_date,
            date(2027, 12, 20),
        )    

    def test_add_months_clamps_january_31_to_february_28(self):
        result = _add_months(
            date(2026, 1, 31),
            1,
        )

        self.assertEqual(
            result,
            date(2026, 2, 28),
        )


    def test_add_months_clamps_march_31_to_april_30(self):
        result = _add_months(
            date(2026, 3, 31),
            1,
        )

        self.assertEqual(
            result,
            date(2026, 4, 30),
        )


    def test_add_months_handles_year_boundary(self):
        result = _add_months(
            date(2026, 12, 31),
            1,
        )

        self.assertEqual(
            result,
            date(2027, 1, 31),
        )


    def test_add_years_converts_february_29_to_february_28(self):
        result = _add_years(
            date(2024, 2, 29),
            1,
        )

        self.assertEqual(
            result,
            date(2025, 2, 28),
        )


    def test_add_years_preserves_normal_date(self):
        result = _add_years(
            date(2026, 11, 20),
            1,
        )

        self.assertEqual(
            result,
            date(2027, 11, 20),
        )    

    def test_create_pm_plan_version_creates_version_number_two_after_existing_version(
        self,
    ):
        pm_plan, first_version = create_pm_plan_with_first_version(
            site=self.site,
            code="PM-SERVICE-008",
            name="Create Version Two Test",
            job_plan_revision=self.job_plan_revision,
            functional_location=self.functional_location,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 20),
            lead_time_days=5,
        )

        activate_pm_plan_version(
            pm_plan_version=first_version,
            effective_from=date(2026, 11, 20),
        )

        second_version = create_pm_plan_version(
            pm_plan=pm_plan,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.functional_location,
            frequency_value=2,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 12, 20),
            lead_time_days=10,
        )

        self.assertEqual(
            second_version.version_number,
            2,
        )

        self.assertEqual(
            second_version.status,
            PMPlanVersion.Status.DRAFT,
        )    

    def test_create_next_pm_plan_version_copies_all_configuration_fields(self):
        pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-COPY-CONFIG-001",
            name="PM Copy Configuration Test",
        )

        first_version = create_pm_plan_version(
            pm_plan=pm_plan,
            job_plan_revision=self.job_plan_revision,
            frequency_value=2,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 12, 1),
            lead_time_days=9,
            schedule_method=PMPlanVersion.ScheduleMethod.FLOATING,
            target_scope=PMPlanVersion.TargetScope.EXACT,
            functional_location=self.functional_location,
            description="Original PM configuration",
        )

        activate_pm_plan_version(
            pm_plan_version=first_version,
            effective_from=date(2026, 11, 20),
            activated_by=self.user,
        )

        next_version = create_next_pm_plan_version(
            pm_plan=pm_plan,
        )

        self.assertEqual(
            next_version.version_number,
            first_version.version_number + 1,
        )

        self.assertEqual(
            next_version.job_plan_revision_id,
            first_version.job_plan_revision_id,
        )

        self.assertEqual(
            next_version.equipment_id,
            first_version.equipment_id,
        )

        self.assertEqual(
            next_version.functional_location_id,
            first_version.functional_location_id,
        )

        self.assertEqual(
            next_version.schedule_method,
            first_version.schedule_method,
        )

        self.assertEqual(
            next_version.frequency_value,
            first_version.frequency_value,
        )

        self.assertEqual(
            next_version.frequency_unit,
            first_version.frequency_unit,
        )

        self.assertEqual(
            next_version.start_date,
            first_version.start_date,
        )

        self.assertEqual(
            next_version.lead_time_days,
            first_version.lead_time_days,
        )

        self.assertEqual(
            next_version.target_scope,
            first_version.target_scope,
        )

        self.assertEqual(
            next_version.description,
            first_version.description,
        )

        self.assertEqual(
            next_version.status,
            PMPlanVersion.Status.DRAFT,
        )

        self.assertIsNone(next_version.effective_from)
        self.assertIsNone(next_version.effective_to)
        self.assertIsNone(next_version.activated_at)
    def test_generate_due_pm_occurrences_includes_target_due_on_as_of_date(self):
        pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-GEN-ASOF-001",
            name="PM Generate As Of Test",
        )

        version = create_pm_plan_version(
            pm_plan=pm_plan,
            job_plan_revision=self.job_plan_revision,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 1),
            lead_time_days=7,
            functional_location=self.functional_location,
           
        )

        activate_pm_plan_version(
            pm_plan_version=version,
            effective_from=date(2026, 11, 1),
            activated_by=self.user,
        )

        target = create_pm_plan_target(
            pm_plan_version=version,
            functional_location=self.functional_location,
            anchor_date=date(2026, 11, 20),
            next_due_date=date(2026, 12, 1),
        )

        occurrences = generate_due_pm_occurrences(
            as_of_date=date(2026, 12, 1),
            horizon_days=0,
        )

        self.assertEqual(len(occurrences), 1)

        self.assertEqual(
            occurrences[0].pm_plan_target_id,
            target.id,
        )

        self.assertEqual(
            occurrences[0].due_date,
            date(2026, 12, 1),
        )
    def test_generate_due_pm_occurrences_includes_target_due_on_cutoff_date(self):
        pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-GEN-CUTOFF-001",
            name="PM Generate Cutoff Test",
        )

        version = create_pm_plan_version(
            pm_plan=pm_plan,
            job_plan_revision=self.job_plan_revision,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 1),
            lead_time_days=7,
            functional_location=self.functional_location,
            
        )

        activate_pm_plan_version(
            pm_plan_version=version,
            effective_from=date(2026, 11, 1),
            activated_by=self.user,
        )

        target = create_pm_plan_target(
            pm_plan_version=version,
            functional_location=self.functional_location,
            anchor_date=date(2026, 11, 20),
            next_due_date=date(2026, 12, 10),
        )

        occurrences = generate_due_pm_occurrences(
            as_of_date=date(2026, 12, 1),
            horizon_days=9,
        )

        self.assertEqual(len(occurrences), 1)

        self.assertEqual(
            occurrences[0].pm_plan_target_id,
            target.id,
        )

        self.assertEqual(
            occurrences[0].due_date,
            date(2026, 12, 10),
        )
    def test_generate_due_pm_occurrences_excludes_target_one_day_after_cutoff(self):
        pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-GEN-AFTER-CUTOFF-001",
            name="PM Generate After Cutoff Test",
        )

        version = create_pm_plan_version(
            pm_plan=pm_plan,
            job_plan_revision=self.job_plan_revision,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 1),
            lead_time_days=7,
            functional_location=self.functional_location,
        )

        activate_pm_plan_version(
            pm_plan_version=version,
            effective_from=date(2026, 11, 1),
            activated_by=self.user,
        )

        target = create_pm_plan_target(
            pm_plan_version=version,
            functional_location=self.functional_location,
            anchor_date=date(2026, 11, 20),
            next_due_date=date(2026, 12, 11),
        )

        occurrences = generate_due_pm_occurrences(
            as_of_date=date(2026, 12, 1),
            horizon_days=9,
        )

        self.assertEqual(occurrences, [])

        self.assertFalse(
            PMOccurrence.objects.filter(
                pm_plan_target=target,
                due_date=date(2026, 12, 11),
            ).exists()
        )
    def test_create_pm_plan_target_descendant_scope_accepts_root_floc(self):
        pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-DESC-ROOT-001",
            name="PM Descendant Root Test",
        )

        equipment_class = EquipmentClass.objects.create(
            code="EC-DESC-ROOT",
            name="Descendant Root Class",
        )

        equipment_type = EquipmentType.objects.create(
            equipment_class=equipment_class,
            code="ET-DESC-ROOT",
            name="Descendant Root Type",
        )

        equipment = Equipment.objects.create(
            site=self.site,
            functional_location=self.functional_location,
            equipment_type=equipment_type,
            tag_number="EQ-DESC-ROOT-001",
            name="Descendant Root Equipment",
        )

        version = create_pm_plan_version(
            pm_plan=pm_plan,
            job_plan_revision=self.job_plan_revision,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 1),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.DESCENDANT_EQUIPMENT,
            functional_location=self.functional_location,
        )

        target = create_pm_plan_target(
            pm_plan_version=version,
            anchor_date=date(2026, 11, 1),
            next_due_date=date(2026, 12, 1),
            equipment=equipment,
            matched_functional_location=self.functional_location,
        )

        self.assertIsNotNone(target)
        self.assertEqual(target.equipment_id, equipment.id)
        self.assertEqual(
            target.matched_functional_location_id,
            self.functional_location.id,
        )
    def test_create_pm_plan_target_descendant_scope_accepts_child_floc(self):
        child_floc = FunctionalLocation.objects.create(
            site=self.site,
            parent=self.functional_location,
            code="FL-SERVICE-TEST-CHILD-001",
            name="Service Test Child Functional Location",
        )

        pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-DESC-CHILD-001",
            name="PM Descendant Child Test",
        )

        equipment_class = EquipmentClass.objects.create(
            code="EC-DESC-CHILD",
            name="Descendant Child Class",
        )

        equipment_type = EquipmentType.objects.create(
            equipment_class=equipment_class,
            code="ET-DESC-CHILD",
            name="Descendant Child Type",
        )

        equipment = Equipment.objects.create(
            site=self.site,
            functional_location=child_floc,
            equipment_type=equipment_type,
            tag_number="EQ-DESC-CHILD-001",
            name="Descendant Child Equipment",
        )

        version = create_pm_plan_version(
            pm_plan=pm_plan,
            job_plan_revision=self.job_plan_revision,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 1),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.DESCENDANT_EQUIPMENT,
            functional_location=self.functional_location,
        )

        target = create_pm_plan_target(
            pm_plan_version=version,
            anchor_date=date(2026, 11, 1),
            next_due_date=date(2026, 12, 1),
            equipment=equipment,
            matched_functional_location=child_floc,
        )

        self.assertIsNotNone(target)
        self.assertEqual(target.equipment_id, equipment.id)
        self.assertEqual(
            target.matched_functional_location_id,
            child_floc.id,
        )

    def test_create_pm_plan_target_descendant_scope_rejects_unrelated_floc(self):
        unrelated_floc = FunctionalLocation.objects.create(
            site=self.site,
            code="FL-SERVICE-TEST-UNRELATED-001",
            name="Unrelated Functional Location",
        )

        pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-DESC-UNRELATED-001",
            name="PM Descendant Unrelated Test",
        )

        equipment_class = EquipmentClass.objects.create(
            code="EC-DESC-UNRELATED",
            name="Descendant Unrelated Class",
        )

        equipment_type = EquipmentType.objects.create(
            equipment_class=equipment_class,
            code="ET-DESC-UNRELATED",
            name="Descendant Unrelated Type",
        )

        equipment = Equipment.objects.create(
            site=self.site,
            functional_location=self.functional_location,
            equipment_type=equipment_type,
            tag_number="EQ-DESC-UNRELATED-001",
            name="Descendant Unrelated Equipment",
        )

        version = create_pm_plan_version(
            pm_plan=pm_plan,
            job_plan_revision=self.job_plan_revision,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 1),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.DESCENDANT_EQUIPMENT,
            functional_location=self.functional_location,
        )

        with self.assertRaises(ValidationError):
            create_pm_plan_target(
                pm_plan_version=version,
                anchor_date=date(2026, 11, 1),
                next_due_date=date(2026, 12, 1),
                equipment=equipment,
                matched_functional_location=unrelated_floc,
            )
    def test_create_pm_plan_target_descendant_scope_rejects_equipment_floc_mismatch(self):
        equipment_floc = FunctionalLocation.objects.create(
            site=self.site,
            parent=self.functional_location,
            code="FL-SERVICE-TEST-EQ-001",
            name="Equipment Functional Location",
        )

        matched_floc = FunctionalLocation.objects.create(
            site=self.site,
            parent=self.functional_location,
            code="FL-SERVICE-TEST-MATCHED-001",
            name="Matched Functional Location",
        )

        pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-DESC-MISMATCH-001",
            name="PM Descendant Mismatch Test",
        )

        equipment_class = EquipmentClass.objects.create(
            code="EC-DESC-MISMATCH",
            name="Descendant Mismatch Class",
        )

        equipment_type = EquipmentType.objects.create(
            equipment_class=equipment_class,
            code="ET-DESC-MISMATCH",
            name="Descendant Mismatch Type",
        )

        equipment = Equipment.objects.create(
            site=self.site,
            functional_location=equipment_floc,
            equipment_type=equipment_type,
            tag_number="EQ-DESC-MISMATCH-001",
            name="Descendant Mismatch Equipment",
        )

        version = create_pm_plan_version(
            pm_plan=pm_plan,
            job_plan_revision=self.job_plan_revision,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 1),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.DESCENDANT_EQUIPMENT,
            functional_location=self.functional_location,
        )

        with self.assertRaises(ValidationError):
            create_pm_plan_target(
                pm_plan_version=version,
                anchor_date=date(2026, 11, 1),
                next_due_date=date(2026, 12, 1),
                equipment=equipment,
                matched_functional_location=matched_floc,
            )

    def test_pm_occurrence_planned_rejects_work_order(self):
        (
            pm_plan,
            version,
            target,
            occurrence,
            work_order,
        ) = self._create_work_order_created_occurrence(
            code="PM-OCC-INVARIANT-PLANNED-001",
            due_date=date(2026, 12, 20),
        )

        occurrence.status = PMOccurrence.Status.PLANNED

        with self.assertRaises(ValidationError) as context:
            occurrence.full_clean()

        self.assertIn("status", context.exception.message_dict)
        self.assertIn(
            "PLANNED",
            str(context.exception.message_dict["status"]),
        )

    def test_pm_occurrence_work_order_created_requires_work_order(self):
        (
            pm_plan,
            version,
            target,
            occurrence,
            work_order,
        ) = self._create_work_order_created_occurrence(
            code="PM-OCC-INVARIANT-WO-001",
            due_date=date(2026, 12, 21),
        )

        occurrence.work_order = None
        occurrence.status = PMOccurrence.Status.WORK_ORDER_CREATED

        with self.assertRaises(ValidationError) as context:
            occurrence.full_clean()

        self.assertIn("work_order", context.exception.message_dict)
        self.assertIn(
            "Work Order",
            str(context.exception.message_dict["work_order"]),
        )

    def test_pm_occurrence_completed_requires_completed_at(self):
        (
            pm_plan,
            version,
            target,
            occurrence,
            work_order,
        ) = self._create_work_order_created_occurrence(
            code="PM-OCC-INVARIANT-COMPLETED-001",
            due_date=date(2026, 12, 22),
        )

        occurrence.status = PMOccurrence.Status.COMPLETED
        occurrence.completed_at = None

        with self.assertRaises(ValidationError) as context:
            occurrence.full_clean()

        self.assertIn("completed_at", context.exception.message_dict)
        self.assertIn(
            "زمان تکمیل",
            str(context.exception.message_dict["completed_at"]),
        )

    def test_pm_occurrence_completed_requires_work_order(self):
        (
            pm_plan,
            version,
            target,
            occurrence,
            work_order,
        ) = self._create_work_order_created_occurrence(
            code="PM-OCC-INVARIANT-COMPLETED-WO-001",
            due_date=date(2026, 12, 23),
        )

        occurrence.status = PMOccurrence.Status.COMPLETED
        occurrence.completed_at = timezone.now()
        occurrence.work_order = None

        with self.assertRaises(ValidationError) as context:
            occurrence.full_clean()

        self.assertIn("work_order", context.exception.message_dict)
        self.assertIn(
            "وجود Work Order",
            str(context.exception.message_dict["work_order"]),
        )

    def test_pm_occurrence_skipped_or_cancelled_rejects_work_order(self):
        for status in [
            PMOccurrence.Status.SKIPPED,
            PMOccurrence.Status.CANCELLED,
        ]:
            with self.subTest(status=status):
                (
                    pm_plan,
                    version,
                    target,
                    occurrence,
                    work_order,
                ) = self._create_work_order_created_occurrence(
                    code=f"PM-OCC-INVARIANT-{status}-001",
                    due_date=date(2026, 12, 24),
                )

                occurrence.status = status

                with self.assertRaises(ValidationError) as context:
                    occurrence.full_clean()

                self.assertIn(
                    "work_order",
                    context.exception.message_dict,
                )
                self.assertIn(
                    "نباید Work Order متصل وجود داشته باشد",
                    str(context.exception.message_dict["work_order"]),
                )

    def test_pm_plan_version_active_requires_effective_from(self):
        pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-VERSION-INVARIANT-ACTIVE-FROM-001",
            name="PM Version Active From Test",
        )

        version = create_pm_plan_version(
            pm_plan=pm_plan,
            job_plan_revision=self.job_plan_revision,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 1),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.EXACT,
            functional_location=self.functional_location,
        )

        version.status = PMPlanVersion.Status.ACTIVE
        version.effective_from = None
        version.activated_at = timezone.now()

        with self.assertRaises(ValidationError) as context:
            version.full_clean()

        self.assertIn(
            "effective_from",
            context.exception.message_dict,
        )

        self.assertIn(
            "تاریخ شروع اعتبار الزامی است",
            str(context.exception.message_dict["effective_from"]),
        )

    def test_pm_plan_version_active_requires_activated_at(self):
        pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-VERSION-INVARIANT-ACTIVATED-001",
            name="PM Version Activated At Test",
        )

        version = create_pm_plan_version(
            pm_plan=pm_plan,
            job_plan_revision=self.job_plan_revision,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 1),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.EXACT,
            functional_location=self.functional_location,
        )

        version.status = PMPlanVersion.Status.ACTIVE
        version.effective_from = date(2026, 11, 1)
        version.activated_at = None

        with self.assertRaises(ValidationError) as context:
            version.full_clean()

        self.assertIn(
            "activated_at",
            context.exception.message_dict,
        )

        self.assertIn(
            "زمان فعال",
            str(context.exception.message_dict["activated_at"]),
        )

    def test_pm_plan_version_active_rejects_effective_to(self):
        pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-VERSION-INVARIANT-ACTIVE-TO-001",
            name="PM Version Active To Test",
        )

        version = create_pm_plan_version(
            pm_plan=pm_plan,
            job_plan_revision=self.job_plan_revision,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 1),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.EXACT,
            functional_location=self.functional_location,
        )

        version.status = PMPlanVersion.Status.ACTIVE
        version.effective_from = date(2026, 11, 1)
        version.activated_at = timezone.now()
        version.effective_to = date(2026, 12, 1)

        with self.assertRaises(ValidationError) as context:
            version.full_clean()

        self.assertIn(
            "effective_to",
            context.exception.message_dict,
        )

        self.assertIn(
            "نسخه فعال نباید تاریخ پایان اعتبار داشته باشد",
            str(context.exception.message_dict["effective_to"]),
        )

    def test_pm_plan_version_superseded_requires_effective_to(self):
        pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-VERSION-INVARIANT-SUPERSEDED-001",
            name="PM Version Superseded Test",
        )

        version = create_pm_plan_version(
            pm_plan=pm_plan,
            job_plan_revision=self.job_plan_revision,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 1),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.EXACT,
            functional_location=self.functional_location,
        )

        activate_pm_plan_version(
            pm_plan_version=version,
            effective_from=date(2026, 11, 1),
            activated_by=self.user,
        )

        version.refresh_from_db()

        version.status = PMPlanVersion.Status.SUPERSEDED
        version.effective_to = None

        with self.assertRaises(ValidationError) as context:
            version.full_clean()

        self.assertIn(
            "effective_to",
            context.exception.message_dict,
        )

        self.assertIn(
            "تاریخ پایان اعتبار",
            str(context.exception.message_dict["effective_to"]),
        )

    def test_pm_plan_version_superseded_rejects_future_effective_to(self):
        pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-VERSION-INVARIANT-FUTURE-001",
            name="PM Version Future Effective To Test",
        )

        version = create_pm_plan_version(
            pm_plan=pm_plan,
            job_plan_revision=self.job_plan_revision,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 1),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.EXACT,
            functional_location=self.functional_location,
        )

        activate_pm_plan_version(
            pm_plan_version=version,
            effective_from=date(2026, 11, 1),
            activated_by=self.user,
        )

        version.refresh_from_db()

        version.status = PMPlanVersion.Status.SUPERSEDED
        version.effective_to = timezone.localdate() + timedelta(days=1)

        with self.assertRaises(ValidationError) as context:
            version.full_clean()

        self.assertIn(
            "effective_to",
            context.exception.message_dict,
        )

        self.assertIn(
            "در آینده",
            str(context.exception.message_dict["effective_to"]),
        )

    def test_pm_plan_version_rejects_effective_to_before_effective_from(self):
        pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-VERSION-INVARIANT-DATES-001",
            name="PM Version Date Range Test",
        )

        version = create_pm_plan_version(
            pm_plan=pm_plan,
            job_plan_revision=self.job_plan_revision,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 20),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.EXACT,
            functional_location=self.functional_location,
        )

        version.effective_from = date(2026, 11, 20)
        version.effective_to = date(2026, 11, 19)

        with self.assertRaises(ValidationError) as context:
            version.full_clean()

        self.assertIn(
            "effective_to",
            context.exception.message_dict,
        )

        self.assertIn(
            "قبل از تاریخ شروع",
            str(context.exception.message_dict["effective_to"]),
        )

    def test_pm_plan_version_rejects_invalid_lifecycle_transition(self):
        pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-VERSION-INVARIANT-TRANSITION-001",
            name="PM Version Lifecycle Transition Test",
        )

        version = create_pm_plan_version(
            pm_plan=pm_plan,
            job_plan_revision=self.job_plan_revision,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 1),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.EXACT,
            functional_location=self.functional_location,
        )

        activate_pm_plan_version(
            pm_plan_version=version,
            effective_from=date(2026, 11, 1),
            activated_by=self.user,
        )

        version.refresh_from_db()

        # ابتدا نسخه را واقعاً SUPERSEDED می‌کنیم
        version.status = PMPlanVersion.Status.SUPERSEDED
        version.effective_to = timezone.localdate()
        version.save(
            update_fields=[
                "status",
                "effective_to",
            ]
        )

        version.refresh_from_db()

        # SUPERSEDED -> ACTIVE نباید مجاز باشد
        version.status = PMPlanVersion.Status.ACTIVE
        version.effective_to = None

        with self.assertRaises(ValidationError) as context:
            version.full_clean()

        self.assertIn(
            "status",
            context.exception.message_dict,
        )

        self.assertIn(
            "انتقال از وضعیت",
            str(context.exception.message_dict["status"]),
        )

    def test_activate_pm_plan_version_rolls_back_when_new_version_save_fails(
        self,
    ):
        today = timezone.localdate()

        pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-ACTIVATE-ROLLBACK-001",
            name="PM Activate Rollback Test",
        )

        first_version = create_pm_plan_version(
            pm_plan=pm_plan,
            job_plan_revision=self.job_plan_revision,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 1),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.EXACT,
            functional_location=self.functional_location,
        )

        self.assertEqual(
            first_version.status,
            PMPlanVersion.Status.DRAFT,
        )

        first_version.refresh_from_db()

        self.assertEqual(
            first_version.status,
            PMPlanVersion.Status.DRAFT,
        )

        activate_pm_plan_version(
            pm_plan_version=first_version,
            effective_from=today,
            activated_by=self.user,
        )

        first_version.refresh_from_db()

        self.assertEqual(
            first_version.status,
            PMPlanVersion.Status.ACTIVE,
        )

        second_version = create_pm_plan_version(
            pm_plan=pm_plan,
            job_plan_revision=self.job_plan_revision,
            frequency_value=2,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 1),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.EXACT,
            functional_location=self.functional_location,
        )

        self.assertEqual(
            second_version.status,
            PMPlanVersion.Status.DRAFT,
        )

        second_version.refresh_from_db()

        self.assertEqual(
            second_version.status,
            PMPlanVersion.Status.DRAFT,
        )

        original_save = PMPlanVersion.save
        save_call_count = {"count": 0}

        def failing_save(instance, *args, **kwargs):
            save_call_count["count"] += 1

            if save_call_count["count"] == 1:
                return original_save(instance, *args, **kwargs)

            raise RuntimeError(
                "Simulated failure during activation"
            )

        with patch.object(
            PMPlanVersion,
            "save",
            autospec=True,
            side_effect=failing_save,
        ):
            with self.assertRaises(RuntimeError):
                activate_pm_plan_version(
                    pm_plan_version=second_version,
                    effective_from=today,
                    activated_by=self.user,
                )

        first_version.refresh_from_db()
        second_version.refresh_from_db()

        self.assertEqual(
            first_version.status,
            PMPlanVersion.Status.ACTIVE,
        )
        self.assertIsNone(
            first_version.effective_to,
        )

        self.assertEqual(
            second_version.status,
            PMPlanVersion.Status.DRAFT,
        )
        self.assertIsNone(
            second_version.effective_from,
        )
        self.assertIsNone(
            second_version.activated_at,
        )

    def test_activate_pm_plan_version_rolls_back_when_current_active_save_fails(
        self,
    ):
        today = timezone.localdate()

        pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-ACTIVATE-ROLLBACK-002",
            name="PM Activate Rollback Current Active Test",
        )

        first_version = create_pm_plan_version(
            pm_plan=pm_plan,
            job_plan_revision=self.job_plan_revision,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 1),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.EXACT,
            functional_location=self.functional_location,
        )

        self.assertEqual(
            first_version.status,
            PMPlanVersion.Status.DRAFT,
        )

        activate_pm_plan_version(
            pm_plan_version=first_version,
            effective_from=today,
            activated_by=self.user,
        )

        first_version.refresh_from_db()

        self.assertEqual(
            first_version.status,
            PMPlanVersion.Status.ACTIVE,
        )
        self.assertIsNone(
            first_version.effective_to,
        )

        second_version = create_pm_plan_version(
            pm_plan=pm_plan,
            job_plan_revision=self.job_plan_revision,
            frequency_value=2,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 1),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.EXACT,
            functional_location=self.functional_location,
        )

        self.assertEqual(
            second_version.status,
            PMPlanVersion.Status.DRAFT,
        )

        def failing_save(instance, *args, **kwargs):
            raise RuntimeError(
                "Simulated failure while saving current active version"
            )

        with patch.object(
            PMPlanVersion,
            "save",
            autospec=True,
            side_effect=failing_save,
        ):
            with self.assertRaises(RuntimeError):
                activate_pm_plan_version(
                    pm_plan_version=second_version,
                    effective_from=today,
                    activated_by=self.user,
                )

        first_version.refresh_from_db()
        second_version.refresh_from_db()

        self.assertEqual(
            first_version.status,
            PMPlanVersion.Status.ACTIVE,
        )
        self.assertIsNone(
            first_version.effective_to,
        )

        self.assertEqual(
            second_version.status,
            PMPlanVersion.Status.DRAFT,
        )
        self.assertIsNone(
            second_version.effective_from,
        )
        self.assertIsNone(
            second_version.activated_at,
        )

    def test_activate_pm_plan_version_rolls_back_when_new_version_validation_fails(
        self,
    ):
        today = timezone.localdate()

        pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-ACTIVATE-ROLLBACK-003",
            name="PM Activate Rollback Validation Test",
        )

        first_version = create_pm_plan_version(
            pm_plan=pm_plan,
            job_plan_revision=self.job_plan_revision,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 1),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.EXACT,
            functional_location=self.functional_location,
        )

        activate_pm_plan_version(
            pm_plan_version=first_version,
            effective_from=today,
            activated_by=self.user,
        )

        first_version.refresh_from_db()

        self.assertEqual(
            first_version.status,
            PMPlanVersion.Status.ACTIVE,
        )
        self.assertIsNone(
            first_version.effective_to,
        )

        second_version = create_pm_plan_version(
            pm_plan=pm_plan,
            job_plan_revision=self.job_plan_revision,
            frequency_value=2,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 1),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.EXACT,
            functional_location=self.functional_location,
        )

        self.assertEqual(
            second_version.status,
            PMPlanVersion.Status.DRAFT,
        )

        original_full_clean = PMPlanVersion.full_clean

        def failing_full_clean(instance, *args, **kwargs):
            if instance.pk == second_version.pk:
                raise ValidationError(
                    {
                        "status": (
                            "Simulated validation failure during activation."
                        )
                    }
                )

            return original_full_clean(
                instance,
                *args,
                **kwargs,
            )

        with patch.object(
            PMPlanVersion,
            "full_clean",
            autospec=True,
            side_effect=failing_full_clean,
        ):
            with self.assertRaises(ValidationError):
                activate_pm_plan_version(
                    pm_plan_version=second_version,
                    effective_from=today,
                    activated_by=self.user,
                )

        first_version.refresh_from_db()
        second_version.refresh_from_db()

        self.assertEqual(
            first_version.status,
            PMPlanVersion.Status.ACTIVE,
        )
        self.assertIsNone(
            first_version.effective_to,
        )

        self.assertEqual(
            second_version.status,
            PMPlanVersion.Status.DRAFT,
        )
        self.assertIsNone(
            second_version.effective_from,
        )
        self.assertIsNone(
            second_version.activated_at,
        )

    def test_resume_pm_plan_version_rolls_back_when_new_version_save_fails(
        self,
    ):
        today = timezone.localdate()

        pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-RESUME-ROLLBACK-001",
            name="PM Resume Rollback Test",
        )

        version = create_pm_plan_version(
            pm_plan=pm_plan,
            job_plan_revision=self.job_plan_revision,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 1),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.EXACT,
            functional_location=self.functional_location,
        )

        activate_pm_plan_version(
            pm_plan_version=version,
            effective_from=today,
            activated_by=self.user,
        )

        version.refresh_from_db()

        self.assertEqual(
            version.status,
            PMPlanVersion.Status.ACTIVE,
        )

        put_pm_plan_version_on_hold(
            pm_plan_version=version,
        )

        version.refresh_from_db()

        self.assertEqual(
            version.status,
            PMPlanVersion.Status.ON_HOLD,
        )

        def failing_save(instance, *args, **kwargs):
            raise RuntimeError(
                "Simulated failure during resume"
            )

        with patch.object(
            PMPlanVersion,
            "save",
            autospec=True,
            side_effect=failing_save,
        ):
            with self.assertRaises(RuntimeError):
                resume_pm_plan_version(
                    pm_plan_version=version,
                )

        version.refresh_from_db()

        self.assertEqual(
            version.status,
            PMPlanVersion.Status.ON_HOLD,
        )

        self.assertIsNone(
            version.effective_to,
        )

    def test_resume_pm_plan_version_rolls_back_when_resumed_version_save_fails(
        self,
    ):
        today = timezone.localdate()

        pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-RESUME-ROLLBACK-002",
            name="PM Resume Rollback With Active Test",
        )

        first_version = create_pm_plan_version(
            pm_plan=pm_plan,
            job_plan_revision=self.job_plan_revision,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 1),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.EXACT,
            functional_location=self.functional_location,
        )

        activate_pm_plan_version(
            pm_plan_version=first_version,
            effective_from=today,
            activated_by=self.user,
        )

        first_version.refresh_from_db()

        self.assertEqual(
            first_version.status,
            PMPlanVersion.Status.ACTIVE,
        )

        second_version = create_next_pm_plan_version(
            pm_plan=pm_plan,
        )

        self.assertEqual(
            second_version.status,
            PMPlanVersion.Status.DRAFT,
        )

        activate_pm_plan_version(
            pm_plan_version=second_version,
            effective_from=today,
            activated_by=self.user,
        )

        second_version.refresh_from_db()

        self.assertEqual(
            second_version.status,
            PMPlanVersion.Status.ACTIVE,
        )

        first_version.refresh_from_db()

        self.assertEqual(
            first_version.status,
            PMPlanVersion.Status.SUPERSEDED,
        )

        put_pm_plan_version_on_hold(
            pm_plan_version=second_version,
        )

        second_version.refresh_from_db()

        self.assertEqual(
            second_version.status,
            PMPlanVersion.Status.ON_HOLD,
        )

        # Create a new ACTIVE version that will be superseded
        # when the ON_HOLD version is resumed.
        third_version = create_next_pm_plan_version(
            pm_plan=pm_plan,
        )

        activate_pm_plan_version(
            pm_plan_version=third_version,
            effective_from=today,
            activated_by=self.user,
        )

        third_version.refresh_from_db()

        self.assertEqual(
            third_version.status,
            PMPlanVersion.Status.ACTIVE,
        )

        second_version.refresh_from_db()

        self.assertEqual(
            second_version.status,
            PMPlanVersion.Status.ON_HOLD,
        )

        original_save = PMPlanVersion.save
        save_call_count = {"count": 0}

        def failing_save(instance, *args, **kwargs):
            save_call_count["count"] += 1

            if save_call_count["count"] == 1:
                return original_save(instance, *args, **kwargs)

            raise RuntimeError(
                "Simulated failure while saving resumed version"
            )

        with patch.object(
            PMPlanVersion,
            "save",
            autospec=True,
            side_effect=failing_save,
        ):
            with self.assertRaises(RuntimeError):
                resume_pm_plan_version(
                    pm_plan_version=second_version,
                )

        third_version.refresh_from_db()
        second_version.refresh_from_db()

        self.assertEqual(
            third_version.status,
            PMPlanVersion.Status.ACTIVE,
        )
        self.assertIsNone(
            third_version.effective_to,
        )

        self.assertEqual(
            second_version.status,
            PMPlanVersion.Status.ON_HOLD,
        )
        self.assertIsNone(
            second_version.effective_to,
        )

    def test_resume_pm_plan_version_rolls_back_when_current_active_save_fails(
        self,
    ):
        today = timezone.localdate()

        pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-RESUME-ROLLBACK-003",
            name="PM Resume Rollback Current Active Save Test",
        )

        first_version = create_pm_plan_version(
            pm_plan=pm_plan,
            job_plan_revision=self.job_plan_revision,
            frequency_value=1,
            frequency_unit=PMPlanVersion.FrequencyUnit.MONTH,
            start_date=date(2026, 11, 1),
            lead_time_days=7,
            target_scope=PMPlanVersion.TargetScope.EXACT,
            functional_location=self.functional_location,
        )

        activate_pm_plan_version(
            pm_plan_version=first_version,
            effective_from=today,
            activated_by=self.user,
        )

        first_version.refresh_from_db()

        self.assertEqual(
            first_version.status,
            PMPlanVersion.Status.ACTIVE,
        )

        second_version = create_next_pm_plan_version(
            pm_plan=pm_plan,
        )

        activate_pm_plan_version(
            pm_plan_version=second_version,
            effective_from=today,
            activated_by=self.user,
        )

        second_version.refresh_from_db()

        self.assertEqual(
            second_version.status,
            PMPlanVersion.Status.ACTIVE,
        )

        put_pm_plan_version_on_hold(
            pm_plan_version=second_version,
        )

        second_version.refresh_from_db()

        self.assertEqual(
            second_version.status,
            PMPlanVersion.Status.ON_HOLD,
        )

        third_version = create_next_pm_plan_version(
            pm_plan=pm_plan,
        )

        activate_pm_plan_version(
            pm_plan_version=third_version,
            effective_from=today,
            activated_by=self.user,
        )

        third_version.refresh_from_db()

        self.assertEqual(
            third_version.status,
            PMPlanVersion.Status.ACTIVE,
        )

        second_version.refresh_from_db()

        self.assertEqual(
            second_version.status,
            PMPlanVersion.Status.ON_HOLD,
        )

        def failing_save(instance, *args, **kwargs):
            raise RuntimeError(
                "Simulated failure while saving current active version"
            )

        with patch.object(
            PMPlanVersion,
            "save",
            autospec=True,
            side_effect=failing_save,
        ):
            with self.assertRaises(RuntimeError):
                resume_pm_plan_version(
                    pm_plan_version=second_version,
                )

        third_version.refresh_from_db()
        second_version.refresh_from_db()

        self.assertEqual(
            third_version.status,
            PMPlanVersion.Status.ACTIVE,
        )
        self.assertIsNone(
            third_version.effective_to,
        )

        self.assertEqual(
            second_version.status,
            PMPlanVersion.Status.ON_HOLD,
        )
        self.assertIsNone(
            second_version.effective_to,
        )

    def test_complete_pm_occurrence_rolls_back_when_target_save_fails(
        self,
    ):
        (
            pm_plan,
            version,
            target,
            occurrence,
            work_order,
        ) = self._create_work_order_created_occurrence(
            code="PM-COMPLETE-ROLLBACK-001",
            due_date=date(2026, 12, 20),
        )

        completed_at = timezone.make_aware(
            datetime(2026, 12, 21, 10, 30)
        )

        def failing_save(instance, *args, **kwargs):
            raise RuntimeError(
                "Simulated failure while saving PMPlanTarget"
            )

        with patch.object(
            PMPlanTarget,
            "save",
            autospec=True,
            side_effect=failing_save,
        ):
            with self.assertRaises(RuntimeError):
                complete_pm_occurrence(
                    occurrence=occurrence,
                    completed_at=completed_at,
                    completion_note="Rollback test",
                )

        occurrence.refresh_from_db()
        target.refresh_from_db()

        self.assertEqual(
            occurrence.status,
            PMOccurrence.Status.WORK_ORDER_CREATED,
        )
        self.assertIsNone(
            occurrence.completed_at,
        )
        self.assertEqual(
            occurrence.completion_note,
            "",
        )

        self.assertIsNone(
            target.last_completed_at,
        )
        self.assertEqual(
            target.next_due_date,
            date(2026, 12, 20),
        )


class PMPlanVersionModelInvariantTests(TestCase):
    def setUp(self):
        self.user = User.objects.create(
            username="pm-version-invariant-user",
        )

        self.organization = Organization.objects.create(
            name="PM Version Invariant Organization",
        )

        self.site = Site.objects.create(
            organization=self.organization,
            name="PM Version Invariant Site",
            code="PMV-SITE",
        )

        self.functional_location = FunctionalLocation.objects.create(
            site=self.site,
            code="PMV-FL-001",
            name="PM Version Invariant FLOC",
        )

        self.job_plan = JobPlan.objects.create(
            site=self.site,
            code="PMV-JP-001",
            name="PM Version Job Plan",
        )

        self.job_plan_revision = JobPlanRevision.objects.create(
            job_plan=self.job_plan,
            revision_number=1,
            status=JobPlanRevision.Status.APPROVED,
            effective_from=date(2026, 1, 1),
            created_by=self.user,
            approved_by=self.user,
            approved_at=timezone.now(),
        )

        self.pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PMV-PM-001",
            name="PM Version Plan",
        )

    def _build_version(self, **overrides):
        data = {
            "pm_plan": self.pm_plan,
            "job_plan_revision": self.job_plan_revision,
            "functional_location": self.functional_location,
            "frequency_value": 1,
            "frequency_unit": PMPlanVersion.FrequencyUnit.MONTH,
            "start_date": date(2026, 11, 1),
            "lead_time_days": 7,
            "target_scope": PMPlanVersion.TargetScope.EXACT,
            "schedule_method": PMPlanVersion.ScheduleMethod.FIXED,
            "version_number": 1,
            "status": PMPlanVersion.Status.DRAFT,
        }

        data.update(overrides)

        return PMPlanVersion(**data)

    def test_active_version_requires_approved_job_plan_revision(self):
        revision = JobPlanRevision.objects.create(
            job_plan=self.job_plan,
            revision_number=2,
            status=JobPlanRevision.Status.DRAFT,
            effective_from=date(2026, 1, 1),
            created_by=self.user,
        )

        version = self._build_version(
            job_plan_revision=revision,
            status=PMPlanVersion.Status.ACTIVE,
            effective_from=date(2026, 11, 1),
            activated_at=timezone.now(),
        )

        with self.assertRaises(ValidationError):
            version.full_clean()

    def test_active_version_requires_effective_from(self):
        version = self._build_version(
            status=PMPlanVersion.Status.ACTIVE,
            effective_from=None,
            activated_at=timezone.now(),
        )

        with self.assertRaises(ValidationError):
            version.full_clean()

    def test_active_version_requires_activated_at(self):
        version = self._build_version(
            status=PMPlanVersion.Status.ACTIVE,
            effective_from=date(2026, 11, 1),
            activated_at=None,
        )

        with self.assertRaises(ValidationError):
            version.full_clean()

    def test_active_version_cannot_have_effective_to(self):
        version = self._build_version(
            status=PMPlanVersion.Status.ACTIVE,
            effective_from=date(2026, 11, 1),
            effective_to=date(2026, 12, 1),
            activated_at=timezone.now(),
        )

        with self.assertRaises(ValidationError):
            version.full_clean()

    def test_superseded_version_requires_effective_to(self):
        version = self._build_version(
            status=PMPlanVersion.Status.SUPERSEDED,
            effective_from=date(2026, 11, 1),
            effective_to=None,
            activated_at=timezone.now(),
        )

        with self.assertRaises(ValidationError):
            version.full_clean()

    def test_superseded_version_cannot_have_future_effective_to(self):
        version = self._build_version(
            status=PMPlanVersion.Status.SUPERSEDED,
            effective_from=date(2026, 11, 1),
            effective_to=date(2027, 1, 1),
            activated_at=timezone.now(),
        )

        with self.assertRaises(ValidationError):
            version.full_clean()        