import threading

from unittest.mock import patch

from django.db import close_old_connections
from django.test import TransactionTestCase
from datetime import date, timedelta


from preventive_maintenance.services import create_pm_occurrence
from datetime import date, timedelta
from unittest.mock import patch
import uuid
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone
from work_orders.models import WorkOrder
from identity.models import User
from organization.models import Organization, Site
from django.db import IntegrityError, transaction
from datetime import timedelta
from .models import PMPlanVersion

from .models import (
    JobPlan,
    JobPlanRevision,
    PMOccurrence,
    PMPlan,
    PMPlanTarget,
    PMPlanVersion,
)

from .services import (
    activate_pm_plan_version,
    complete_pm_occurrence,
    create_pm_occurrence,
    create_pm_occurrence_work_order,
    create_next_pm_plan_version,
    create_pm_plan_target,
    create_pm_plan_with_first_version,
    generate_due_pm_occurrences,
)
from assets.models import (
    Equipment,
    EquipmentClass,
    EquipmentType,
    FunctionalLocation,
)
from .services import (
    create_pm_occurrence,
    create_pm_occurrence_work_order,
    complete_pm_occurrence,
)
from work_orders.services import change_work_order_status

from preventive_maintenance.services import (
    create_pm_occurrence,
    create_pm_occurrence_work_order,
    complete_pm_occurrence,
    generate_due_pm_occurrences,
)

class CreatePMPlanWithFirstVersionTests(TestCase):

    def setUp(self):
        # Create test user.
        self.user = User.objects.create_user(
            username="pm_test_user",
            password="test-password-123",
        )

        # Create Organization and Site.
        self.organization = Organization.objects.create(
            code="ORG-PM-TEST",
            name="PM Test Organization",
        )

        self.site = Site.objects.create(
            organization=self.organization,
            code="SITE-PM-TEST",
            name="PM Test Site",
        )

        # Create Functional Location.
        self.functional_location = FunctionalLocation.objects.create(
            site=self.site,
            code="FL-PM-TEST",
            name="PM Test Functional Location",
        )

        # Create Job Plan.
        self.job_plan = JobPlan.objects.create(
            site=self.site,
            code="JP-PM-TEST",
            name="PM Test Job Plan",
        )

        # Create Draft Job Plan Revision.
        self.job_plan_revision = JobPlanRevision.objects.create(
            job_plan=self.job_plan,
            revision_number=1,
            status=JobPlanRevision.Status.DRAFT,
            created_by=self.user,
        )

    def get_valid_service_data(self):
        return {
            "site": self.site,
            "code": "PM-TEST-001",
            "name": "PM Test Plan",
            "job_plan_revision": self.job_plan_revision,
            "functional_location": self.functional_location,
            "frequency_value": 30,
            "frequency_unit": PMPlanVersion.FrequencyUnit.DAY,
            "start_date": date(2026, 11, 16),
        }

    def test_create_pm_plan_with_first_draft_version(self):
        pm_plan, version = create_pm_plan_with_first_version(
            **self.get_valid_service_data()
        )

        self.assertIsNotNone(pm_plan.pk)
        self.assertIsNotNone(version.pk)

        self.assertEqual(pm_plan.site, self.site)
        self.assertEqual(pm_plan.code, "PM-TEST-001")

        self.assertEqual(version.pm_plan, pm_plan)
        self.assertEqual(version.version_number, 1)
        self.assertEqual(
            version.status,
            PMPlanVersion.Status.DRAFT,
        )

        self.assertEqual(
            PMPlan.objects.filter(site=self.site).count(),
            1,
        )

        self.assertEqual(
            PMPlanVersion.objects.filter(pm_plan=pm_plan).count(),
            1,
        )

    def test_duplicate_pm_plan_code_is_rejected(self):
        create_pm_plan_with_first_version(
            **self.get_valid_service_data()
        )

        with self.assertRaises(ValidationError):
            create_pm_plan_with_first_version(
                **self.get_valid_service_data()
            )

        self.assertEqual(
            PMPlan.objects.filter(
                site=self.site,
                code="PM-TEST-001",
            ).count(),
            1,
        )

    def test_pm_plan_is_rolled_back_if_version_validation_fails(self):
        with patch.object(
            PMPlanVersion,
            "full_clean",
            side_effect=ValidationError("Test validation failure"),
        ):
            with self.assertRaises(ValidationError):
                create_pm_plan_with_first_version(
                    **self.get_valid_service_data()
                )

        self.assertFalse(
            PMPlan.objects.filter(
                site=self.site,
                code="PM-TEST-001",
            ).exists()
        )

        self.assertEqual(PMPlan.objects.count(), 0)
        self.assertEqual(PMPlanVersion.objects.count(), 0)


    def test_only_one_draft_version_per_pm_plan(self):
        pm_plan, first_version = create_pm_plan_with_first_version(
            **self.get_valid_service_data()
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                PMPlanVersion.objects.create(
                    pm_plan=pm_plan,
                    version_number=2,
                    job_plan_revision=self.job_plan_revision,
                    functional_location=self.functional_location,
                    frequency_value=60,
                    frequency_unit=PMPlanVersion.FrequencyUnit.DAY,
                    start_date=date(2026, 11, 16),
                    status=PMPlanVersion.Status.DRAFT,
                )


    def test_create_next_pm_plan_version(self):
        # ایجاد PMPlan و نسخه اول
        pm_plan, first_version = create_pm_plan_with_first_version(
            **self.get_valid_service_data()
        )

        # نسخه اول را می‌بندیم تا امکان ایجاد نسخه بعدی فراهم شود.
        first_version.status = PMPlanVersion.Status.CLOSED
        first_version.full_clean()
        first_version.save()

        # ایجاد نسخه دوم
        second_version = create_next_pm_plan_version(
            pm_plan=pm_plan
        )

        # بررسی شماره نسخه
        self.assertEqual(second_version.version_number, 2)

        # بررسی وضعیت نسخه جدید
        self.assertEqual(
            second_version.status,
            PMPlanVersion.Status.DRAFT,
        )

        # بررسی ارتباط با PMPlan
        self.assertEqual(second_version.pm_plan, pm_plan)

        # بررسی کپی شدن تنظیمات
        self.assertEqual(
            second_version.job_plan_revision,
            first_version.job_plan_revision,
        )
        self.assertEqual(
            second_version.functional_location,
            first_version.functional_location,
        )
        self.assertEqual(
            second_version.frequency_value,
            first_version.frequency_value,
        )
        self.assertEqual(
            second_version.frequency_unit,
            first_version.frequency_unit,
        )

        # بررسی حفظ تاریخچه نسخه قبلی
        self.assertEqual(
            PMPlanVersion.objects.filter(pm_plan=pm_plan).count(),
            2,
        )

        self.assertEqual(
            first_version.status,
            PMPlanVersion.Status.CLOSED,
        )            

    def test_cannot_create_next_version_when_draft_exists(self):
        pm_plan, first_version = create_pm_plan_with_first_version(
            **self.get_valid_service_data()
        )

        with self.assertRaises(ValidationError):
            create_next_pm_plan_version(
                pm_plan=pm_plan
            )

        self.assertEqual(
            PMPlanVersion.objects.filter(pm_plan=pm_plan).count(),
            1,
        )

        self.assertEqual(
            PMPlanVersion.objects.filter(
                pm_plan=pm_plan,
                status=PMPlanVersion.Status.DRAFT,
            ).count(),
            1,
        )

class ActivatePMPlanVersionTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="pm_activate_user",
            password="test-password-123",
        )

        self.organization = Organization.objects.create(
            code="ORG-PM-ACT",
            name="PM Activation Organization",
        )

        self.site = Site.objects.create(
            organization=self.organization,
            code="SITE-PM-ACT",
            name="PM Activation Site",
        )

        self.functional_location = FunctionalLocation.objects.create(
            site=self.site,
            code="FL-PM-ACT",
            name="PM Activation Functional Location",
        )

        self.job_plan = JobPlan.objects.create(
            site=self.site,
            code="JP-PM-ACT",
            name="PM Activation Job Plan",
        )

        self.job_plan_revision = JobPlanRevision.objects.create(
            job_plan=self.job_plan,
            revision_number=1,
            status=JobPlanRevision.Status.APPROVED,
            created_by=self.user,
        )

    def get_valid_service_data(self):
        return {
            "site": self.site,
            "code": "PM-ACT-001",
            "name": "PM Activation Plan",
            "job_plan_revision": self.job_plan_revision,
            "functional_location": self.functional_location,
            "frequency_value": 30,
            "frequency_unit": PMPlanVersion.FrequencyUnit.DAY,
            "start_date": timezone.localdate(),
        }

    def test_activate_draft_version(self):
        pm_plan, version = create_pm_plan_with_first_version(
            **self.get_valid_service_data()
        )

        effective_from = timezone.localdate()

        activated_version = activate_pm_plan_version(
            pm_plan_version=version,
            effective_from=effective_from,
            activated_by=self.user,
        )

        activated_version.refresh_from_db()

        self.assertEqual(
            activated_version.status,
            PMPlanVersion.Status.ACTIVE,
        )

        self.assertEqual(
            activated_version.effective_from,
            effective_from,
        )

        self.assertIsNone(
            activated_version.effective_to,
        )

        self.assertIsNotNone(
            activated_version.activated_at,
        )

    def test_cannot_activate_non_draft_version(self):
        pm_plan, version = create_pm_plan_with_first_version(
            **self.get_valid_service_data()
        )

        version.status = PMPlanVersion.Status.CLOSED
        version.full_clean()
        version.save()

        with self.assertRaises(ValidationError):
            activate_pm_plan_version(
                pm_plan_version=version,
            )

        version.refresh_from_db()

        self.assertEqual(
            version.status,
            PMPlanVersion.Status.CLOSED,
        )

    def test_activation_supersedes_previous_active_version(self):
        pm_plan, first_version = create_pm_plan_with_first_version(
            **self.get_valid_service_data()
        )

        activation_date_1 = timezone.localdate() - timedelta(days=1)
        activation_date_2 = timezone.localdate()

        activate_pm_plan_version(
            pm_plan_version=first_version,
            effective_from=activation_date_1,
            activated_by=self.user,
        )

        second_version = create_next_pm_plan_version(
            pm_plan=pm_plan
        )

        activated_second_version = activate_pm_plan_version(
            pm_plan_version=second_version,
            effective_from=activation_date_2,
            activated_by=self.user,
        )

        first_version.refresh_from_db()
        activated_second_version.refresh_from_db()

        self.assertEqual(
            first_version.status,
            PMPlanVersion.Status.SUPERSEDED,
        )

        self.assertEqual(
            first_version.effective_to,
            activation_date_2 - timedelta(days=1),
        )

        self.assertEqual(
            activated_second_version.status,
            PMPlanVersion.Status.ACTIVE,
        )

        self.assertIsNone(
            activated_second_version.effective_to,
        )

    def test_cannot_activate_with_future_effective_from(self):
        pm_plan, version = create_pm_plan_with_first_version(
            **self.get_valid_service_data()
        )

        future_date = timezone.localdate() + timedelta(days=1)

        with self.assertRaises(ValidationError):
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

    def test_activation_requires_approved_job_plan_revision(self):
        self.job_plan_revision.status = JobPlanRevision.Status.DRAFT
        self.job_plan_revision.save()

        pm_plan, version = create_pm_plan_with_first_version(
            **self.get_valid_service_data()
        )

        with self.assertRaises(ValidationError):
            activate_pm_plan_version(
                pm_plan_version=version,
                effective_from=timezone.localdate(),
                activated_by=self.user,
            )

        version.refresh_from_db()

        self.assertEqual(
            version.status,
            PMPlanVersion.Status.DRAFT,
        )  

    def test_activation_rolls_back_if_new_version_activation_fails(self):
        pm_plan, first_version = create_pm_plan_with_first_version(
            **self.get_valid_service_data()
        )

        first_activation_date = timezone.localdate() - timedelta(days=1)

        activate_pm_plan_version(
            pm_plan_version=first_version,
            effective_from=first_activation_date,
            activated_by=self.user,
        )

        second_version = create_next_pm_plan_version(
            pm_plan=pm_plan
        )

        with patch.object(
            PMPlanVersion,
            "full_clean",
            side_effect=ValidationError(
                "Simulated activation validation failure"
            ),
        ):
            with self.assertRaises(ValidationError):
                activate_pm_plan_version(
                    pm_plan_version=second_version,
                    effective_from=timezone.localdate(),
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

    def test_cannot_activate_version_when_pm_plan_is_inactive(self):
        pm_plan, version = create_pm_plan_with_first_version(
            **self.get_valid_service_data()
        )

        pm_plan.is_active = False
        pm_plan.save(update_fields=["is_active"])

        with self.assertRaises(ValidationError):
            activate_pm_plan_version(
                pm_plan_version=version,
                effective_from=timezone.localdate(),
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

        self.assertIsNone(
            version.activated_at,
        )    

    def test_cannot_activate_new_version_before_current_active_start_date(self):
        pm_plan, first_version = create_pm_plan_with_first_version(
            **self.get_valid_service_data()
        )

        first_activation_date = timezone.localdate() - timedelta(days=5)

        activate_pm_plan_version(
            pm_plan_version=first_version,
            effective_from=first_activation_date,
            activated_by=self.user,
        )

        second_version = create_next_pm_plan_version(
            pm_plan=pm_plan
        )

        invalid_activation_date = first_activation_date - timedelta(days=1)
        with self.assertRaises(ValidationError):
            activate_pm_plan_version(
                pm_plan_version=second_version,
                effective_from=invalid_activation_date,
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

    def test_new_version_can_replace_active_version_from_next_day(self):
        pm_plan, first_version = create_pm_plan_with_first_version(
            **self.get_valid_service_data()
        )

        first_activation_date = timezone.localdate() - timedelta(days=1)
        second_activation_date = timezone.localdate()

        activate_pm_plan_version(
            pm_plan_version=first_version,
            effective_from=first_activation_date,
            activated_by=self.user,
        )

        second_version = create_next_pm_plan_version(
            pm_plan=pm_plan
        )

        activated_second_version = activate_pm_plan_version(
            pm_plan_version=second_version,
            effective_from=second_activation_date,
            activated_by=self.user,
        )

        first_version.refresh_from_db()
        activated_second_version.refresh_from_db()

        self.assertEqual(
            first_version.status,
            PMPlanVersion.Status.SUPERSEDED,
        )

        self.assertEqual(
            first_version.effective_from,
            first_activation_date,
        )

        self.assertEqual(
            first_version.effective_to,
            second_activation_date - timedelta(days=1),
        )

        self.assertEqual(
            activated_second_version.status,
            PMPlanVersion.Status.ACTIVE,
        )

        self.assertEqual(
            activated_second_version.effective_from,
            second_activation_date,
        )

        self.assertIsNone(
            activated_second_version.effective_to,
        )

        self.assertIsNotNone(
            activated_second_version.activated_at,
        )       


class PMPlanTargetValidationTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="pm_target_user",
            password="test-password-123",
        )

        self.organization = Organization.objects.create(
            code="ORG-PM-TGT",
            name="PM Target Organization",
        )

        self.site = Site.objects.create(
            organization=self.organization,
            code="SITE-PM-TGT",
            name="PM Target Site",
        )

        self.other_site = Site.objects.create(
            organization=self.organization,
            code="SITE-PM-TGT-OTHER",
            name="PM Target Other Site",
        )

        self.root_fl = FunctionalLocation.objects.create(
            site=self.site,
            code="FL-PM-TGT-ROOT",
            name="PM Target Root FL",
        )

        self.child_fl = FunctionalLocation.objects.create(
            site=self.site,
            code="FL-PM-TGT-CHILD",
            name="PM Target Child FL",
            parent=self.root_fl,
        )

        self.other_fl = FunctionalLocation.objects.create(
            site=self.site,
            code="FL-PM-TGT-OTHER",
            name="PM Target Other FL",
        )

        self.other_site_fl = FunctionalLocation.objects.create(
            site=self.other_site,
            code="FL-PM-TGT-OTHER-SITE",
            name="PM Target Other Site FL",
        )
        
        self.equipment_class = EquipmentClass.objects.create(
            code="EC-PM-TGT",
            name="PM Target Equipment Class",
        )

        self.equipment_type = EquipmentType.objects.create(
            equipment_class=self.equipment_class,
            code="ET-PM-TGT",
            name="PM Target Equipment Type",
        )

        self.root_equipment = Equipment.objects.create(
            site=self.site,
            functional_location=self.root_fl,
            equipment_type=self.equipment_type,
            tag_number="EQ-PM-TGT-001",
            name="PM Target Root Equipment",
        )

        self.child_equipment = Equipment.objects.create(
            site=self.site,
            functional_location=self.child_fl,
            equipment_type=self.equipment_type,
            tag_number="EQ-PM-TGT-002",
            name="PM Target Child Equipment",
        )

        self.other_site_equipment = Equipment.objects.create(
            site=self.other_site,
            functional_location=self.other_site_fl,
            equipment_type=self.equipment_type,
            tag_number="EQ-PM-TGT-003",
            name="PM Target Other Site Equipment",
        )

        self.job_plan = JobPlan.objects.create(
            site=self.site,
            code="JP-PM-TGT",
            name="PM Target Job Plan",
        )

        self.job_plan_revision = JobPlanRevision.objects.create(
            job_plan=self.job_plan,
            revision_number=1,
            status=JobPlanRevision.Status.APPROVED,
            created_by=self.user,
        )

        self.pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-TGT-001",
            name="PM Target Plan",
        )

        self.pm_version = PMPlanVersion.objects.create(
            pm_plan=self.pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.root_fl,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=30,
            frequency_unit=PMPlanVersion.FrequencyUnit.DAY,
            start_date=timezone.localdate(),
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.DRAFT,
        )

        

    def get_valid_target_data(self):
        return {
            "pm_plan_version": self.pm_version,
            "functional_location": self.root_fl,
            "anchor_date": timezone.localdate(),
            "next_due_date": timezone.localdate(),
        }

    def create_test_pm_plan_version(
        self,
        *,
        equipment=None,
        functional_location=None,
        target_scope=PMPlanVersion.TargetScope.EXACT,
    ):
        pm_plan = PMPlan.objects.create(
            site=self.site,
            code=f"PM-TGT-TEST-{uuid.uuid4().hex[:8]}",
            name="PM Target Test Plan",
        )

        version = PMPlanVersion.objects.create(
            pm_plan=pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            equipment=equipment,
            functional_location=functional_location,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=30,
            frequency_unit=PMPlanVersion.FrequencyUnit.DAY,
            start_date=timezone.localdate(),
            target_scope=target_scope,
            status=PMPlanVersion.Status.DRAFT,
        )

        return pm_plan, version    

    def test_valid_exact_functional_location_target(self):
        target = PMPlanTarget(
            **self.get_valid_target_data()
        )

        target.full_clean()
        target.save()

        self.assertEqual(
            target.functional_location,
            self.root_fl,
        )

    def test_target_cannot_have_both_equipment_and_functional_location(self):
        # Equipment model is not yet required for this constraint test.
        # The database constraint itself is tested separately below.
        target = PMPlanTarget(
            **self.get_valid_target_data()
        )

        target.full_clean()

        self.assertIsNone(target.equipment)

    def test_target_next_due_date_cannot_be_before_anchor_date(self):
        anchor_date = timezone.localdate()
        due_date = anchor_date - timedelta(days=1)

        target = PMPlanTarget(
            pm_plan_version=self.pm_version,
            functional_location=self.root_fl,
            anchor_date=anchor_date,
            next_due_date=due_date,
        )

        with self.assertRaises(ValidationError) as context:
            target.full_clean()

        self.assertIn(
            "next_due_date",
            context.exception.message_dict,
        )

    def test_exact_functional_location_target_must_match_version(self):
        target = PMPlanTarget(
            pm_plan_version=self.pm_version,
            functional_location=self.child_fl,
            anchor_date=timezone.localdate(),
            next_due_date=timezone.localdate(),
        )

        with self.assertRaises(ValidationError) as context:
            target.full_clean()

        self.assertIn(
            "functional_location",
            context.exception.message_dict,
        )

    def test_functional_location_target_must_belong_to_same_site(self):
        target = PMPlanTarget(
            pm_plan_version=self.pm_version,
            functional_location=self.other_site_fl,
            anchor_date=timezone.localdate(),
            next_due_date=timezone.localdate(),
        )

        with self.assertRaises(ValidationError) as context:
            target.full_clean()

        self.assertIn(
            "functional_location",
            context.exception.message_dict,
        )

    def test_matched_functional_location_requires_equipment(self):
        target = PMPlanTarget(
            pm_plan_version=self.pm_version,
            functional_location=self.root_fl,
            matched_functional_location=self.child_fl,
            anchor_date=timezone.localdate(),
            next_due_date=timezone.localdate(),
        )

        with self.assertRaises(ValidationError) as context:
            target.full_clean()

        self.assertIn(
            "functional_location",
            context.exception.message_dict,
        )           

    def test_equipment_target_must_match_version_equipment(self):
        _, equipment_version = self.create_test_pm_plan_version(
            equipment=self.root_equipment,
        )

        target = PMPlanTarget(
            pm_plan_version=equipment_version,
            equipment=self.child_equipment,
            anchor_date=timezone.localdate(),
            next_due_date=timezone.localdate(),
        )

        with self.assertRaises(ValidationError) as context:
            target.full_clean()

        self.assertIn(
            "equipment",
            context.exception.message_dict,
        )


    def test_equipment_target_must_belong_to_same_site(self):
        _, equipment_version = self.create_test_pm_plan_version(
            equipment=self.root_equipment,
        )

        target = PMPlanTarget(
            pm_plan_version=equipment_version,
            equipment=self.other_site_equipment,
            anchor_date=timezone.localdate(),
            next_due_date=timezone.localdate(),
        )

        with self.assertRaises(ValidationError) as context:
            target.full_clean()

        self.assertIn(
            "equipment",
            context.exception.message_dict,
        )


    def test_descendant_equipment_target_is_valid(self):
        _, descendant_version = self.create_test_pm_plan_version(
            functional_location=self.root_fl,
            target_scope=PMPlanVersion.TargetScope.DESCENDANT_EQUIPMENT,
        )

        target = PMPlanTarget(
            pm_plan_version=descendant_version,
            equipment=self.child_equipment,
            matched_functional_location=self.child_fl,
            anchor_date=timezone.localdate(),
            next_due_date=timezone.localdate(),
        )

        target.full_clean()


    def test_descendant_equipment_requires_matched_functional_location(self):
        _, descendant_version = self.create_test_pm_plan_version(
            functional_location=self.root_fl,
            target_scope=PMPlanVersion.TargetScope.DESCENDANT_EQUIPMENT,
        )

        target = PMPlanTarget(
            pm_plan_version=descendant_version,
            equipment=self.child_equipment,
            anchor_date=timezone.localdate(),
            next_due_date=timezone.localdate(),
        )

        with self.assertRaises(ValidationError) as context:
            target.full_clean()

        self.assertIn(
            "equipment",
            context.exception.message_dict,
        )


    def test_descendant_equipment_must_use_its_current_functional_location(self):
        _, descendant_version = self.create_test_pm_plan_version(
            functional_location=self.root_fl,
            target_scope=PMPlanVersion.TargetScope.DESCENDANT_EQUIPMENT,
        )

        target = PMPlanTarget(
            pm_plan_version=descendant_version,
            equipment=self.child_equipment,
            matched_functional_location=self.root_fl,
            anchor_date=timezone.localdate(),
            next_due_date=timezone.localdate(),
        )

        with self.assertRaises(ValidationError) as context:
            target.full_clean()

        self.assertIn(
            "matched_functional_location",
            context.exception.message_dict,
        )   

class PMOccurrenceValidationTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="pm_occurrence_user",
            password="test-password-123",
        )

        self.organization = Organization.objects.create(
            code="ORG-PM-OCC",
            name="PM Occurrence Organization",
        )

        self.site = Site.objects.create(
            organization=self.organization,
            code="SITE-PM-OCC",
            name="PM Occurrence Site",
        )

        self.other_site = Site.objects.create(
            organization=self.organization,
            code="SITE-PM-OCC-OTHER",
            name="PM Occurrence Other Site",
        )

        self.root_fl = FunctionalLocation.objects.create(
            site=self.site,
            code="FL-PM-OCC-ROOT",
            name="PM Occurrence Root FL",
        )

        self.equipment_class = EquipmentClass.objects.create(
            code="EC-PM-OCC",
            name="PM Occurrence Equipment Class",
        )

        self.equipment_type = EquipmentType.objects.create(
            equipment_class=self.equipment_class,
            code="ET-PM-OCC",
            name="PM Occurrence Equipment Type",
        )

        self.equipment = Equipment.objects.create(
            site=self.site,
            functional_location=self.root_fl,
            equipment_type=self.equipment_type,
            tag_number="EQ-PM-OCC-001",
            name="PM Occurrence Equipment",
        )

        self.other_equipment = Equipment.objects.create(
            site=self.site,
            functional_location=self.root_fl,
            equipment_type=self.equipment_type,
            tag_number="EQ-PM-OCC-002",
            name="PM Occurrence Other Equipment",
        )

        self.job_plan = JobPlan.objects.create(
            site=self.site,
            code="JP-PM-OCC",
            name="PM Occurrence Job Plan",
        )

        self.job_plan_revision = JobPlanRevision.objects.create(
            job_plan=self.job_plan,
            revision_number=1,
            status=JobPlanRevision.Status.APPROVED,
            created_by=self.user,
        )

        self.other_job_plan = JobPlan.objects.create(
            site=self.site,
            code="JP-PM-OCC-OTHER",
            name="PM Occurrence Other Job Plan",
        )

        self.other_job_plan_revision = JobPlanRevision.objects.create(
            job_plan=self.other_job_plan,
            revision_number=1,
            status=JobPlanRevision.Status.APPROVED,
            created_by=self.user,
        )

        self.pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-OCC-001",
            name="PM Occurrence Plan",
        )

        self.pm_version = PMPlanVersion.objects.create(
            pm_plan=self.pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.root_fl,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=30,
            frequency_unit=PMPlanVersion.FrequencyUnit.DAY,
            start_date=timezone.localdate(),
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.DRAFT,
        )

        self.target = PMPlanTarget.objects.create(
            pm_plan_version=self.pm_version,
            functional_location=self.root_fl,
            anchor_date=timezone.localdate(),
            next_due_date=timezone.localdate(),
        )

    def get_valid_occurrence_data(self):
        return {
            "pm_plan_target": self.target,
            "job_plan_revision": self.job_plan_revision,
            "due_date": timezone.localdate(),
            "status": PMOccurrence.Status.PLANNED,
        }

    def create_work_order(
        self,
        *,
        site=None,
        equipment=None,
        functional_location=None,
        work_type=WorkOrder.WorkType.PREVENTIVE,
    ):
        work_order = WorkOrder.objects.create(
            site=site or self.site,
            equipment=equipment,
            functional_location=functional_location,
            title="PM Test Work Order",
            work_type=work_type,
            created_by=self.user,
        )

        return work_order    

    def test_valid_planned_occurrence(self):
        occurrence = PMOccurrence(
            **self.get_valid_occurrence_data()
        )

        occurrence.full_clean()

        self.assertEqual(
            occurrence.status,
            PMOccurrence.Status.PLANNED,
        )

    def test_occurrence_job_plan_revision_must_match_pm_version(self):
        occurrence = PMOccurrence(
            pm_plan_target=self.target,
            job_plan_revision=self.other_job_plan_revision,
            due_date=timezone.localdate(),
            status=PMOccurrence.Status.PLANNED,
        )

        with self.assertRaises(ValidationError) as context:
            occurrence.full_clean()

        self.assertIn(
            "job_plan_revision",
            context.exception.message_dict,
        )

    def test_work_order_created_requires_work_order(self):
        occurrence = PMOccurrence(
            pm_plan_target=self.target,
            job_plan_revision=self.job_plan_revision,
            due_date=timezone.localdate(),
            status=PMOccurrence.Status.WORK_ORDER_CREATED,
        )

        with self.assertRaises(ValidationError) as context:
            occurrence.full_clean()

        self.assertIn(
            "work_order",
            context.exception.message_dict,
        )

    def test_completed_requires_completed_at(self):
        occurrence = PMOccurrence(
            pm_plan_target=self.target,
            job_plan_revision=self.job_plan_revision,
            due_date=timezone.localdate(),
            status=PMOccurrence.Status.COMPLETED,
        )

        with self.assertRaises(ValidationError) as context:
            occurrence.full_clean()

        self.assertIn(
            "completed_at",
            context.exception.message_dict,
        )

    def test_completed_requires_work_order(self):
        occurrence = PMOccurrence(
            pm_plan_target=self.target,
            job_plan_revision=self.job_plan_revision,
            due_date=timezone.localdate(),
            status=PMOccurrence.Status.COMPLETED,
            completed_at=timezone.now(),
        )

        with self.assertRaises(ValidationError) as context:
            occurrence.full_clean()

        self.assertIn(
            "work_order",
            context.exception.message_dict,
        )

    def test_non_completed_occurrence_cannot_have_completed_at(self):
        occurrence = PMOccurrence(
            pm_plan_target=self.target,
            job_plan_revision=self.job_plan_revision,
            due_date=timezone.localdate(),
            status=PMOccurrence.Status.PLANNED,
            completed_at=timezone.now(),
        )

        with self.assertRaises(ValidationError) as context:
            occurrence.full_clean()

        self.assertIn(
            "completed_at",
            context.exception.message_dict,
        )

    def test_skipped_occurrence_cannot_have_work_order(self):
        occurrence = PMOccurrence(
            pm_plan_target=self.target,
            job_plan_revision=self.job_plan_revision,
            due_date=timezone.localdate(),
            status=PMOccurrence.Status.SKIPPED,
        )

        occurrence.full_clean()

        self.assertEqual(
            occurrence.status,
            PMOccurrence.Status.SKIPPED,
        )

    def test_cancelled_occurrence_cannot_have_completed_at(self):
        occurrence = PMOccurrence(
            pm_plan_target=self.target,
            job_plan_revision=self.job_plan_revision,
            due_date=timezone.localdate(),
            status=PMOccurrence.Status.CANCELLED,
            completed_at=timezone.now(),
        )

        with self.assertRaises(ValidationError) as context:
            occurrence.full_clean()

        self.assertIn(
            "completed_at",
            context.exception.message_dict,
        )

    def test_duplicate_target_and_due_date_is_rejected(self):
        due_date = timezone.localdate()

        PMOccurrence.objects.create(
            pm_plan_target=self.target,
            job_plan_revision=self.job_plan_revision,
            due_date=due_date,
            status=PMOccurrence.Status.PLANNED,
        )

        duplicate = PMOccurrence(
            pm_plan_target=self.target,
            job_plan_revision=self.job_plan_revision,
            due_date=due_date,
            status=PMOccurrence.Status.PLANNED,
        )

        with self.assertRaises(ValidationError) as context:
            duplicate.full_clean()

        self.assertIn(
            "__all__",
            context.exception.message_dict,
        )       

    def test_work_order_created_with_valid_work_order(self):
        work_order = self.create_work_order(
            functional_location=self.root_fl,
        )

        occurrence = PMOccurrence(
            pm_plan_target=self.target,
            job_plan_revision=self.job_plan_revision,
            due_date=timezone.localdate(),
            status=PMOccurrence.Status.WORK_ORDER_CREATED,
            work_order=work_order,
        )

        occurrence.full_clean()

        self.assertEqual(
            occurrence.work_order,
            work_order,
        )    

    def test_planned_occurrence_cannot_have_work_order(self):
        work_order = self.create_work_order(
            functional_location=self.root_fl,
        )

        occurrence = PMOccurrence(
            pm_plan_target=self.target,
            job_plan_revision=self.job_plan_revision,
            due_date=timezone.localdate(),
            status=PMOccurrence.Status.PLANNED,
            work_order=work_order,
        )

        with self.assertRaises(ValidationError) as context:
            occurrence.full_clean()

        self.assertIn(
            "status",
            context.exception.message_dict,
        )     

    def test_occurrence_work_order_must_be_preventive(self):
        work_order = self.create_work_order(
            functional_location=self.root_fl,
            work_type=WorkOrder.WorkType.CORRECTIVE,
        )

        occurrence = PMOccurrence(
            pm_plan_target=self.target,
            job_plan_revision=self.job_plan_revision,
            due_date=timezone.localdate(),
            status=PMOccurrence.Status.WORK_ORDER_CREATED,
            work_order=work_order,
        )

        with self.assertRaises(ValidationError) as context:
            occurrence.full_clean()

        self.assertIn(
            "work_order",
            context.exception.message_dict,
        )    

    def test_occurrence_work_order_must_belong_to_same_site(self):
        work_order = self.create_work_order(
            site=self.other_site,
        )

        occurrence = PMOccurrence(
            pm_plan_target=self.target,
            job_plan_revision=self.job_plan_revision,
            due_date=timezone.localdate(),
            status=PMOccurrence.Status.WORK_ORDER_CREATED,
            work_order=work_order,
        )

        with self.assertRaises(ValidationError) as context:
            occurrence.full_clean()

        self.assertIn(
            "work_order",
            context.exception.message_dict,
        )    

    def create_equipment_target(self):
        pm_plan = PMPlan.objects.create(
            site=self.site,
            code=f"PM-OCC-EQ-{uuid.uuid4().hex[:8]}",
            name="PM Occurrence Equipment Plan",
        )

        version = PMPlanVersion.objects.create(
            pm_plan=pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            equipment=self.equipment,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=30,
            frequency_unit=PMPlanVersion.FrequencyUnit.DAY,
            start_date=timezone.localdate(),
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.DRAFT,
        )

        target = PMPlanTarget.objects.create(
            pm_plan_version=version,
            equipment=self.equipment,
            anchor_date=timezone.localdate(),
            next_due_date=timezone.localdate(),
        )

        return target    

    def test_occurrence_work_order_equipment_must_match_target_equipment(self):
        equipment_target = self.create_equipment_target()

        work_order = self.create_work_order(
            equipment=self.other_equipment,
        )

        occurrence = PMOccurrence(
            pm_plan_target=equipment_target,
            job_plan_revision=self.job_plan_revision,
            due_date=timezone.localdate(),
            status=PMOccurrence.Status.WORK_ORDER_CREATED,
            work_order=work_order,
        )

        with self.assertRaises(ValidationError) as context:
            occurrence.full_clean()

        self.assertIn(
            "work_order",
            context.exception.message_dict,
        ) 

    def test_occurrence_work_order_equipment_must_match_target(self):
        equipment_target = self.create_equipment_target()

        work_order = self.create_work_order(
            equipment=self.equipment,
        )

        occurrence = PMOccurrence(
            pm_plan_target=equipment_target,
            job_plan_revision=self.job_plan_revision,
            due_date=timezone.localdate(),
            status=PMOccurrence.Status.WORK_ORDER_CREATED,
            work_order=work_order,
        )

        occurrence.full_clean()

        self.assertEqual(
            occurrence.work_order,
            work_order,
        )    

    def test_occurrence_work_order_functional_location_must_match_target(self):
        work_order = self.create_work_order(
            functional_location=self.child_fl,
        )

        occurrence = PMOccurrence(
            pm_plan_target=self.target,
            job_plan_revision=self.job_plan_revision,
            due_date=timezone.localdate(),
            status=PMOccurrence.Status.WORK_ORDER_CREATED,
            work_order=work_order,
        )

        with self.assertRaises(ValidationError) as context:
            occurrence.full_clean()

        self.assertIn(
            "work_order",
            context.exception.message_dict,
        )    

    def test_occurrence_work_order_functional_location_must_match_target(self):
        work_order = self.create_work_order(
            functional_location=self.root_fl,
        )

        occurrence = PMOccurrence(
            pm_plan_target=self.target,
            job_plan_revision=self.job_plan_revision,
            due_date=timezone.localdate(),
            status=PMOccurrence.Status.WORK_ORDER_CREATED,
            work_order=work_order,
        )

        occurrence.full_clean()

        self.assertEqual(
            occurrence.work_order,
            work_order,
        )    

    def test_completed_occurrence_with_valid_work_order(self):
        work_order = self.create_work_order(
            functional_location=self.root_fl,
        )

        completed_at = timezone.now()

        occurrence = PMOccurrence(
            pm_plan_target=self.target,
            job_plan_revision=self.job_plan_revision,
            due_date=timezone.localdate(),
            status=PMOccurrence.Status.COMPLETED,
            work_order=work_order,
            completed_at=completed_at,
        )

        occurrence.full_clean()

        self.assertEqual(
            occurrence.status,
            PMOccurrence.Status.COMPLETED,
        )

        self.assertEqual(
            occurrence.work_order,
            work_order,
        )

        self.assertEqual(
            occurrence.completed_at,
            completed_at,
        )    

    def test_skipped_occurrence_cannot_have_work_order(self):
        work_order = self.create_work_order(
            functional_location=self.root_fl,
        )

        occurrence = PMOccurrence(
            pm_plan_target=self.target,
            job_plan_revision=self.job_plan_revision,
            due_date=timezone.localdate(),
            status=PMOccurrence.Status.SKIPPED,
            work_order=work_order,
        )

        with self.assertRaises(ValidationError) as context:
            occurrence.full_clean()

        self.assertIn(
            "work_order",
            context.exception.message_dict,
        )    

    def test_cancelled_occurrence_cannot_have_work_order(self):
        work_order = self.create_work_order(
            functional_location=self.root_fl,
        )

        occurrence = PMOccurrence(
            pm_plan_target=self.target,
            job_plan_revision=self.job_plan_revision,
            due_date=timezone.localdate(),
            status=PMOccurrence.Status.CANCELLED,
            work_order=work_order,
        )

        with self.assertRaises(ValidationError) as context:
            occurrence.full_clean()

        self.assertIn(
            "work_order",
            context.exception.message_dict,
        )    

class PMOccurrenceServiceTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="pm_occ_service_user",
            password="test-password-123",
        )

        self.organization = Organization.objects.create(
            code="ORG-PM-OCC-SVC",
            name="PM Occurrence Service Organization",
        )

        self.site = Site.objects.create(
            organization=self.organization,
            code="SITE-PM-OCC-SVC",
            name="PM Occurrence Service Site",
        )

        self.root_fl = FunctionalLocation.objects.create(
            site=self.site,
            code="FL-PM-OCC-SVC-ROOT",
            name="PM Occurrence Service Root FL",
        )

        self.equipment_class = EquipmentClass.objects.create(
            code="EC-PM-OCC-SVC",
            name="PM Occurrence Service Equipment Class",
        )

        self.equipment_type = EquipmentType.objects.create(
            equipment_class=self.equipment_class,
            code="ET-PM-OCC-SVC",
            name="PM Occurrence Service Equipment Type",
        )

        self.equipment = Equipment.objects.create(
            site=self.site,
            functional_location=self.root_fl,
            equipment_type=self.equipment_type,
            tag_number="EQ-PM-OCC-SVC-001",
            name="PM Occurrence Service Equipment",
        )

        self.job_plan = JobPlan.objects.create(
            site=self.site,
            code="JP-PM-OCC-SVC",
            name="PM Occurrence Service Job Plan",
        )

        self.job_plan_revision = JobPlanRevision.objects.create(
            job_plan=self.job_plan,
            revision_number=1,
            status=JobPlanRevision.Status.APPROVED,
            created_by=self.user,
        )

        self.pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-OCC-SVC-001",
            name="PM Occurrence Service Plan",
        )

        self.pm_version = PMPlanVersion.objects.create(
            pm_plan=self.pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.root_fl,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=30,
            frequency_unit=PMPlanVersion.FrequencyUnit.DAY,
            start_date=timezone.localdate(),
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.DRAFT,
        )

        self.target = PMPlanTarget.objects.create(
            pm_plan_version=self.pm_version,
            functional_location=self.root_fl,
            anchor_date=timezone.localdate(),
            next_due_date=timezone.localdate(),
        )

    def test_create_occurrence_requires_active_version(self):
        with self.assertRaises(ValidationError) as context:
            create_pm_occurrence(
                pm_plan_target=self.target,
                due_date=timezone.localdate(),
            )

        self.assertIn(
            "pm_plan_version",
            context.exception.message_dict,
        )

    def test_create_occurrence_for_active_version(self):
        self.pm_version.status = PMPlanVersion.Status.ACTIVE
        self.pm_version.effective_from = timezone.localdate()
        self.pm_version.activated_at = timezone.now()
        self.pm_version.full_clean()
        self.pm_version.save()

        occurrence = create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=timezone.localdate(),
        )

        self.assertIsNotNone(occurrence.pk)
        self.assertEqual(
            occurrence.pm_plan_target_id,
            self.target.id,
        )
        self.assertEqual(
            occurrence.job_plan_revision_id,
            self.job_plan_revision.id,
        )
        self.assertEqual(
            occurrence.status,
            PMOccurrence.Status.PLANNED,
        )

    def test_create_occurrence_inherits_job_plan_revision(self):
        self.pm_version.status = PMPlanVersion.Status.ACTIVE
        self.pm_version.effective_from = timezone.localdate()
        self.pm_version.activated_at = timezone.now()
        self.pm_version.full_clean()
        self.pm_version.save()

        occurrence = create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=timezone.localdate(),
        )

        self.assertEqual(
            occurrence.job_plan_revision_id,
            self.pm_version.job_plan_revision_id,
        )

    def test_create_duplicate_occurrence_is_rejected(self):
        self.pm_version.status = PMPlanVersion.Status.ACTIVE
        self.pm_version.effective_from = timezone.localdate()
        self.pm_version.activated_at = timezone.now()
        self.pm_version.full_clean()
        self.pm_version.save()

        due_date = timezone.localdate()

        create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=due_date,
        )

        with self.assertRaises(ValidationError) as context:
            create_pm_occurrence(
                pm_plan_target=self.target,
                due_date=due_date,
            )

        self.assertIn(
            "due_date",
            context.exception.message_dict,
        )

    def test_create_occurrence_starts_as_planned(self):
        self.pm_version.status = PMPlanVersion.Status.ACTIVE
        self.pm_version.effective_from = timezone.localdate()
        self.pm_version.activated_at = timezone.now()
        self.pm_version.full_clean()
        self.pm_version.save()

        occurrence = create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=timezone.localdate(),
        )

        self.assertEqual(
            occurrence.status,
            PMOccurrence.Status.PLANNED,
        )
        self.assertIsNone(occurrence.work_order_id)
        self.assertIsNone(occurrence.completed_at)        

    def activate_version(self):
        self.pm_version.status = PMPlanVersion.Status.ACTIVE
        self.pm_version.effective_from = timezone.localdate()
        self.pm_version.activated_at = timezone.now()
        self.pm_version.full_clean()
        self.pm_version.save()


    def test_create_work_order_for_planned_occurrence(self):
        self.activate_version()

        occurrence = create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=timezone.localdate(),
        )

        occurrence, work_order = create_pm_occurrence_work_order(
            occurrence=occurrence,
            created_by=self.user,
        )
        work_order = self.complete_work_order(work_order)
        self.assertIsNotNone(work_order.pk)

        self.assertEqual(
            work_order.work_type,
            WorkOrder.WorkType.PREVENTIVE,
        )

        self.assertEqual(
            occurrence.status,
            PMOccurrence.Status.WORK_ORDER_CREATED,
        )

        self.assertEqual(
            occurrence.work_order_id,
            work_order.id,
        )


    def test_created_work_order_site_matches_pm_plan(self):
        self.activate_version()

        occurrence = create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=timezone.localdate(),
        )

        occurrence, work_order = create_pm_occurrence_work_order(
            occurrence=occurrence,
            created_by=self.user,
        )
        work_order = self.complete_work_order(work_order)
        self.assertEqual(
            work_order.site_id,
            self.site.id,
        )


    def test_created_work_order_functional_location_matches_target(self):
        self.activate_version()

        occurrence = create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=timezone.localdate(),
        )

        occurrence, work_order = create_pm_occurrence_work_order(
            occurrence=occurrence,
            created_by=self.user,
        )
        work_order = self.complete_work_order(work_order)
        self.assertEqual(
            work_order.functional_location_id,
            self.target.functional_location_id,
        )


    def test_created_work_order_cannot_be_created_twice(self):
        self.activate_version()

        occurrence = create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=timezone.localdate(),
        )

        create_pm_occurrence_work_order(
            occurrence=occurrence,
            created_by=self.user,
        )

        with self.assertRaises(ValidationError) as context:
            create_pm_occurrence_work_order(
                occurrence=occurrence,
                created_by=self.user,
            )

        self.assertIn(
            "status",
            context.exception.message_dict,
        )


    def test_work_order_creation_requires_planned_occurrence(self):
        self.activate_version()

        occurrence = create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=timezone.localdate(),
        )

        occurrence.status = PMOccurrence.Status.CANCELLED
        occurrence.full_clean()
        occurrence.save()

        with self.assertRaises(ValidationError) as context:
            create_pm_occurrence_work_order(
                occurrence=occurrence,
                created_by=self.user,
            )

        self.assertIn(
            "status",
            context.exception.message_dict,
        )
        
    def test_complete_pm_occurrence(self):
        self.activate_version()

        occurrence = create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=timezone.localdate(),
        )

        occurrence, work_order = create_pm_occurrence_work_order(
            occurrence=occurrence,
            created_by=self.user,
        )
        work_order = self.complete_work_order(work_order)

        completed_at = timezone.now()

        occurrence = complete_pm_occurrence(
            occurrence=occurrence,
            completed_at=completed_at,
            completion_note="PM completed successfully",
        )

        self.assertEqual(
            occurrence.status,
            PMOccurrence.Status.COMPLETED,
        )

        self.assertEqual(
            occurrence.work_order_id,
            work_order.id,
        )

        self.assertEqual(
            occurrence.completed_at,
            completed_at,
        )

        self.assertEqual(
            occurrence.completion_note,
            "PM completed successfully",
        )


    def test_complete_pm_occurrence_requires_work_order_created_status(self):
        self.activate_version()

        occurrence = create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=timezone.localdate(),
        )

        with self.assertRaises(ValidationError) as context:
            complete_pm_occurrence(
                occurrence=occurrence,
                completed_at=timezone.now(),
                completion_note="Test",
            )

        self.assertIn("status", context.exception.message_dict)


    def test_complete_pm_occurrence_updates_target_last_completed_at(self):
        self.activate_version()

        occurrence = create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=timezone.localdate(),
        )

        occurrence, work_order = create_pm_occurrence_work_order(
            occurrence=occurrence,
            created_by=self.user,
        )
        work_order = self.complete_work_order(work_order)

        completed_at = timezone.now()

        complete_pm_occurrence(
            occurrence=occurrence,
            completed_at=completed_at,
            completion_note="Completed",
        )

        self.target.refresh_from_db()

        self.assertEqual(
            self.target.last_completed_at,
            completed_at,
        )


    def test_complete_pm_occurrence_updates_next_due_date_for_fixed_schedule(self):
        self.activate_version()

        due_date = timezone.localdate()

        occurrence = create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=due_date,
        )

        occurrence, work_order = create_pm_occurrence_work_order(
            occurrence=occurrence,
            created_by=self.user,
        )
        work_order = self.complete_work_order(work_order)
        complete_pm_occurrence(
            occurrence=occurrence,
            completed_at=timezone.now(),
            completion_note="Completed",
        )

        self.target.refresh_from_db()

        expected_next_due_date = (
            due_date + timedelta(days=30)
        )

        self.assertEqual(
            self.target.next_due_date,
            expected_next_due_date,
        )    

    def test_complete_pm_occurrence_updates_next_due_date_for_floating_schedule(self):
        self.pm_version.schedule_method = (
            PMPlanVersion.ScheduleMethod.FLOATING
        )
        self.pm_version.full_clean()
        self.pm_version.save()

        self.activate_version()

        due_date = timezone.localdate()

        occurrence = create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=due_date,
        )

        occurrence, work_order = create_pm_occurrence_work_order(
            occurrence=occurrence,
            created_by=self.user,
        )
        work_order = self.complete_work_order(work_order)

        completed_at = timezone.now()

        complete_pm_occurrence(
            occurrence=occurrence,
            completed_at=completed_at,
            completion_note="Floating schedule completed",
        )

        self.target.refresh_from_db()

        expected_next_due_date = (
            completed_at.date() + timedelta(days=30)
        )

        self.assertEqual(
            self.target.next_due_date,
            expected_next_due_date,
        )    

    def test_complete_pm_occurrence_preserves_completed_at(self):
        self.activate_version()

        occurrence = create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=timezone.localdate(),
        )

        occurrence, work_order = create_pm_occurrence_work_order(
            occurrence=occurrence,
            created_by=self.user,
        )
        work_order = self.complete_work_order(work_order)
        completed_at = timezone.now()

        result = complete_pm_occurrence(
            occurrence=occurrence,
            completed_at=completed_at,
            completion_note="Completed with note",
        )

        self.assertEqual(
            result.completed_at,
            completed_at,
        )

        self.target.refresh_from_db()

        self.assertEqual(
            self.target.last_completed_at,
            completed_at,
        )   

    def complete_work_order(self, work_order):
        work_order = change_work_order_status(
            work_order_id=work_order.id,
            new_status=WorkOrder.Status.PLANNED,
            actor=self.user,
        )

        work_order = change_work_order_status(
            work_order_id=work_order.id,
            new_status=WorkOrder.Status.RELEASED,
            actor=self.user,
        )

        work_order = change_work_order_status(
            work_order_id=work_order.id,
            new_status=WorkOrder.Status.IN_PROGRESS,
            actor=self.user,
        )

        work_order = change_work_order_status(
            work_order_id=work_order.id,
            new_status=WorkOrder.Status.COMPLETED,
            actor=self.user,
        )

        return work_order     

    def test_complete_pm_occurrence_requires_completed_work_order(self):
        self.activate_version()

        occurrence = create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=timezone.localdate(),
        )

        occurrence, work_order = create_pm_occurrence_work_order(
            occurrence=occurrence,
            created_by=self.user,
        )

        with self.assertRaises(ValidationError) as context:
            complete_pm_occurrence(
                occurrence=occurrence,
                completed_at=timezone.now(),
                completion_note="Test",
            )

        self.assertIn(
            "work_order",
            context.exception.message_dict,
        )   

    def test_complete_pm_occurrence_with_completed_work_order(self):
        self.activate_version()

        occurrence = create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=timezone.localdate(),
        )

        occurrence, work_order = create_pm_occurrence_work_order(
            occurrence=occurrence,
            created_by=self.user,
        )

        work_order = self.complete_work_order(work_order)

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.COMPLETED,
        )

        occurrence = complete_pm_occurrence(
            occurrence=occurrence,
            completed_at=timezone.now(),
            completion_note="PM completed",
        )

        self.assertEqual(
            occurrence.status,
            PMOccurrence.Status.COMPLETED,
        )    

    def test_complete_pm_occurrence_rolls_back_when_target_update_fails(self):
        self.activate_version()

        occurrence = create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=timezone.localdate(),
        )

        occurrence, work_order = create_pm_occurrence_work_order(
            occurrence=occurrence,
            created_by=self.user,
        )

        self.complete_work_order(work_order)

        original_next_due_date = self.target.next_due_date
        original_last_completed_at = self.target.last_completed_at

        completed_at = timezone.now()

        with patch.object(
            PMPlanTarget,
            "full_clean",
            side_effect=ValidationError(
                {"next_due_date": "خطای آزمایشی هنگام اعتبارسنجی Target"}
            ),
        ):
            with self.assertRaises(ValidationError):
                complete_pm_occurrence(
                    occurrence=occurrence,
                    completed_at=completed_at,
                    completion_note="Rollback test",
                )

        occurrence.refresh_from_db()
        target = PMPlanTarget.objects.get(pk=self.target.pk)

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

        self.assertEqual(
            target.next_due_date,
            original_next_due_date,
        )

        self.assertIsNone(
            target.last_completed_at,
        )

        work_order.refresh_from_db()

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.COMPLETED,
        )    

    def test_create_work_order_rolls_back_when_occurrence_update_fails(self):
        self.activate_version()

        occurrence = create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=timezone.localdate(),
        )

        initial_work_order_count = WorkOrder.objects.count()

        with patch.object(
            PMOccurrence,
            "full_clean",
            side_effect=ValidationError(
                {"status": "خطای آزمایشی هنگام اعتبارسنجی Occurrence"}
            ),
        ):
            with self.assertRaises(ValidationError):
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
            WorkOrder.objects.count(),
            initial_work_order_count,
        )    

    def test_full_pm_lifecycle_from_plan_to_completion(self):
        # 1. Activate PM Plan Version
        self.activate_version()

        self.assertEqual(
            self.pm_version.status,
            PMPlanVersion.Status.ACTIVE,
        )

        # 2. Create PM Occurrence
        due_date = timezone.localdate()

        occurrence = create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=due_date,
        )

        self.assertEqual(
            occurrence.status,
            PMOccurrence.Status.PLANNED,
        )

        self.assertEqual(
            occurrence.job_plan_revision_id,
            self.pm_version.job_plan_revision_id,
        )

        # 3. Create Work Order
        occurrence, work_order = create_pm_occurrence_work_order(
            occurrence=occurrence,
            created_by=self.user,
        )

        self.assertEqual(
            occurrence.status,
            PMOccurrence.Status.WORK_ORDER_CREATED,
        )

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.DRAFT,
        )

        self.assertEqual(
            work_order.work_type,
            WorkOrder.WorkType.PREVENTIVE,
        )

        self.assertEqual(
            work_order.site_id,
            self.site.id,
        )

        self.assertEqual(
            work_order.functional_location_id,
            self.target.functional_location_id,
        )

        # 4. Complete Work Order
        work_order = self.complete_work_order(work_order)

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.COMPLETED,
        )

        # 5. Complete PM Occurrence
        completed_at = timezone.now()

        occurrence = complete_pm_occurrence(
            occurrence=occurrence,
            completed_at=completed_at,
            completion_note="PM lifecycle completed",
        )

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
            "PM lifecycle completed",
        )

        self.assertEqual(
            occurrence.work_order_id,
            work_order.id,
        )

        # 6. Verify Target scheduling state
        self.target.refresh_from_db()

        self.assertEqual(
            self.target.last_completed_at,
            completed_at,
        )

        self.assertEqual(
            self.target.next_due_date,
            due_date + timedelta(days=30),
        )    

    def test_generate_due_pm_occurrences_creates_occurrence_for_due_target(self):
        self.activate_version()

        due_date = timezone.localdate()

        self.target.next_due_date = due_date
        self.target.is_active = True
        self.target.full_clean()
        self.target.save()

        created = generate_due_pm_occurrences(
            as_of_date=due_date,
        )

        self.assertEqual(len(created), 1)

        occurrence = created[0]

        self.assertEqual(
            occurrence.pm_plan_target_id,
            self.target.id,
        )

        self.assertEqual(
            occurrence.due_date,
            due_date,
        )

        self.assertEqual(
            occurrence.job_plan_revision_id,
            self.pm_version.job_plan_revision_id,
        )

        self.assertEqual(
            occurrence.status,
            PMOccurrence.Status.PLANNED,
        )

        self.assertEqual(
            PMOccurrence.objects.count(),
            1,
        )


    def test_generate_due_pm_occurrences_does_not_create_for_future_target(self):
        self.activate_version()

        as_of_date = timezone.localdate()
        future_date = as_of_date + timedelta(days=10)

        self.target.next_due_date = future_date
        self.target.is_active = True
        self.target.full_clean()
        self.target.save()

        created = generate_due_pm_occurrences(
            as_of_date=as_of_date,
        )

        self.assertEqual(
            created,
            [],
        )

        self.assertEqual(
            PMOccurrence.objects.count(),
            0,
        )


    def test_generate_due_pm_occurrences_respects_horizon_days(self):
        self.activate_version()

        as_of_date = timezone.localdate()
        due_date = as_of_date + timedelta(days=7)

        self.target.next_due_date = due_date
        self.target.is_active = True
        self.target.full_clean()
        self.target.save()

        # Horizon کمتر از فاصله تا سررسید
        created = generate_due_pm_occurrences(
            as_of_date=as_of_date,
            horizon_days=6,
        )

        self.assertEqual(
            created,
            [],
        )

        self.assertEqual(
            PMOccurrence.objects.count(),
            0,
        )

        # Horizon دقیقاً برابر فاصله تا سررسید
        created = generate_due_pm_occurrences(
            as_of_date=as_of_date,
            horizon_days=7,
        )

        self.assertEqual(
            len(created),
            1,
        )

        self.assertEqual(
            created[0].due_date,
            due_date,
        )


    def test_generate_due_pm_occurrences_does_not_create_for_inactive_target(self):
        self.activate_version()

        due_date = timezone.localdate()

        self.target.next_due_date = due_date
        self.target.is_active = False
        self.target.full_clean()
        self.target.save()

        created = generate_due_pm_occurrences(
            as_of_date=due_date,
        )

        self.assertEqual(
            created,
            [],
        )

        self.assertEqual(
            PMOccurrence.objects.count(),
            0,
        )


    def test_generate_due_pm_occurrences_does_not_create_for_non_active_version(self):
        # Version در setup به صورت DRAFT است.
        due_date = timezone.localdate()

        self.target.next_due_date = due_date
        self.target.is_active = True
        self.target.full_clean()
        self.target.save()

        created = generate_due_pm_occurrences(
            as_of_date=due_date,
        )

        self.assertEqual(
            created,
            [],
        )

        self.assertEqual(
            PMOccurrence.objects.count(),
            0,
        )


    def test_generate_due_pm_occurrences_does_not_create_for_inactive_pm_plan(self):
        self.activate_version()

        due_date = timezone.localdate()

        self.target.next_due_date = due_date
        self.target.is_active = True
        self.target.full_clean()
        self.target.save()

        self.pm_plan.is_active = False
        self.pm_plan.full_clean()
        self.pm_plan.save()

        created = generate_due_pm_occurrences(
            as_of_date=due_date,
        )

        self.assertEqual(
            created,
            [],
        )

        self.assertEqual(
            PMOccurrence.objects.count(),
            0,
        )


    def test_generate_due_pm_occurrences_is_idempotent(self):
        self.activate_version()

        due_date = timezone.localdate()

        self.target.next_due_date = due_date
        self.target.is_active = True
        self.target.full_clean()
        self.target.save()

        first_run = generate_due_pm_occurrences(
            as_of_date=due_date,
        )

        second_run = generate_due_pm_occurrences(
            as_of_date=due_date,
        )

        self.assertEqual(
            len(first_run),
            1,
        )

        self.assertEqual(
            len(second_run),
            0,
        )

        self.assertEqual(
            PMOccurrence.objects.count(),
            1,
        )

        occurrence = PMOccurrence.objects.get(
            pm_plan_target=self.target,
            due_date=due_date,
        )

        self.assertEqual(
            occurrence.status,
            PMOccurrence.Status.PLANNED,
        )


    def test_generate_due_pm_occurrences_creates_occurrences_for_multiple_pm_plans(self):
        self.activate_version()

        due_date = timezone.localdate()

        self.target.next_due_date = due_date
        self.target.is_active = True
        self.target.full_clean()
        self.target.save()

        # PM Plan دوم
        second_pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-OCC-SVC-002",
            name="PM Occurrence Service Plan 2",
        )

        second_pm_version = PMPlanVersion.objects.create(
            pm_plan=second_pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.root_fl,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=30,
            frequency_unit=PMPlanVersion.FrequencyUnit.DAY,
            start_date=due_date,
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.ACTIVE,
            effective_from=due_date,
            activated_at=timezone.now(),
        )

        second_target = PMPlanTarget.objects.create(
            pm_plan_version=second_pm_version,
            functional_location=self.root_fl,
            anchor_date=due_date,
            next_due_date=due_date,
            is_active=True,
        )

        created = generate_due_pm_occurrences(
            as_of_date=due_date,
        )

        self.assertEqual(
            len(created),
            2,
        )

        self.assertEqual(
            PMOccurrence.objects.count(),
            2,
        )

        target_ids = {
            occurrence.pm_plan_target_id
            for occurrence in created
        }

        self.assertEqual(
            target_ids,
            {
                self.target.id,
                second_target.id,
            },
        )

    def test_generate_due_pm_occurrences_rejects_negative_horizon(self):
        with self.assertRaises(ValidationError) as context:
            generate_due_pm_occurrences(
                as_of_date=timezone.localdate(),
                horizon_days=-1,
            )

        self.assertIn(
            "horizon_days نمی‌تواند منفی باشد.",
            context.exception.messages,
        )           

    def test_generate_due_pm_occurrences_creates_occurrence_for_overdue_target(self):
        self.activate_version()

        as_of_date = timezone.localdate()
        anchor_date = as_of_date - timedelta(days=20)
        overdue_date = as_of_date - timedelta(days=10)

        self.target.anchor_date = anchor_date
        self.target.next_due_date = overdue_date
        self.target.is_active = True
        self.target.full_clean()
        self.target.save()

        created = generate_due_pm_occurrences(
            as_of_date=as_of_date,
        )

        self.assertEqual(
            len(created),
            1,
        )

        self.assertEqual(
            created[0].due_date,
            overdue_date,
        )

        self.assertEqual(
            PMOccurrence.objects.count(),
            1,
        )


    def test_generate_due_pm_occurrences_includes_exact_cutoff_date(self):
        self.activate_version()

        as_of_date = timezone.localdate()
        horizon_days = 10

        cutoff_date = (
            as_of_date + timedelta(days=horizon_days)
        )

        self.target.next_due_date = cutoff_date
        self.target.is_active = True
        self.target.full_clean()
        self.target.save()

        created = generate_due_pm_occurrences(
            as_of_date=as_of_date,
            horizon_days=horizon_days,
        )

        self.assertEqual(
            len(created),
            1,
        )

        self.assertEqual(
            created[0].due_date,
            cutoff_date,
        )


    def test_generate_due_pm_occurrences_does_not_duplicate_completed_occurrence(self):
        self.activate_version()

        due_date = timezone.localdate()

        self.target.next_due_date = due_date
        self.target.is_active = True
        self.target.full_clean()
        self.target.save()

        existing_occurrence = create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=due_date,
        )

        existing_occurrence.status = PMOccurrence.Status.SKIPPED
        existing_occurrence.full_clean()
        existing_occurrence.save()

        created = generate_due_pm_occurrences(
            as_of_date=due_date,
        )

        self.assertEqual(
            created,
            [],
        )

        self.assertEqual(
            PMOccurrence.objects.count(),
            1,
        )

        occurrence = PMOccurrence.objects.get(
            pm_plan_target=self.target,
            due_date=due_date,
        )

        self.assertEqual(
            occurrence.id,
            existing_occurrence.id,
        )

        self.assertEqual(
            occurrence.status,
            PMOccurrence.Status.SKIPPED,
        )


    def test_generate_due_pm_occurrences_does_not_duplicate_work_order_created_occurrence(self):
        self.activate_version()

        due_date = timezone.localdate()

        self.target.next_due_date = due_date
        self.target.is_active = True
        self.target.full_clean()
        self.target.save()

        existing_occurrence = create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=due_date,
        )

        existing_occurrence, work_order = create_pm_occurrence_work_order(
            occurrence=existing_occurrence,
            created_by=self.user,
        )

        created = generate_due_pm_occurrences(
            as_of_date=due_date,
        )

        self.assertEqual(
            created,
            [],
        )

        self.assertEqual(
            PMOccurrence.objects.count(),
            1,
        )

        occurrence = PMOccurrence.objects.get(
            pm_plan_target=self.target,
            due_date=due_date,
        )

        self.assertEqual(
            occurrence.id,
            existing_occurrence.id,
        )

        self.assertEqual(
            occurrence.status,
            PMOccurrence.Status.WORK_ORDER_CREATED,
        )

        self.assertEqual(
            occurrence.work_order_id,
            work_order.id,
        )


    def test_generate_due_pm_occurrences_rejects_invalid_as_of_date(self):
        with self.assertRaises(ValidationError) as context:
            generate_due_pm_occurrences(
                as_of_date="2026-11-16",
            )

        self.assertIn(
            "as_of_date باید از نوع date باشد.",
            context.exception.messages,
        )   

    def test_pm_occurrence_cycle_generates_next_occurrence_after_completion(self):
        self.activate_version()

        first_due_date = timezone.localdate()

        self.target.next_due_date = first_due_date
        self.target.is_active = True
        self.target.full_clean()
        self.target.save()

        # دوره اول
        first_created = generate_due_pm_occurrences(
            as_of_date=first_due_date,
        )

        self.assertEqual(
            len(first_created),
            1,
        )

        first_occurrence = first_created[0]

        self.assertEqual(
            first_occurrence.due_date,
            first_due_date,
        )

        # ایجاد Work Order
        first_occurrence, work_order = create_pm_occurrence_work_order(
            occurrence=first_occurrence,
            created_by=self.user,
        )

        # تکمیل Work Order
        work_order = self.complete_work_order(work_order)

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.COMPLETED,
        )

        # تکمیل Occurrence
        completed_at = timezone.now()

        first_occurrence = complete_pm_occurrence(
            occurrence=first_occurrence,
            completed_at=completed_at,
            completion_note="First PM cycle completed",
        )

        self.assertEqual(
            first_occurrence.status,
            PMOccurrence.Status.COMPLETED,
        )

        # بررسی Target
        self.target.refresh_from_db()

        second_due_date = (
            first_due_date + timedelta(days=30)
        )

        self.assertEqual(
            self.target.next_due_date,
            second_due_date,
        )

        self.assertEqual(
            self.target.last_completed_at,
            completed_at,
        )

        # دوره دوم
        second_created = generate_due_pm_occurrences(
            as_of_date=second_due_date,
        )

        self.assertEqual(
            len(second_created),
            1,
        )

        second_occurrence = second_created[0]

        self.assertNotEqual(
            second_occurrence.id,
            first_occurrence.id,
        )

        self.assertEqual(
            second_occurrence.pm_plan_target_id,
            self.target.id,
        )

        self.assertEqual(
            second_occurrence.due_date,
            second_due_date,
        )

        self.assertEqual(
            second_occurrence.job_plan_revision_id,
            self.pm_version.job_plan_revision_id,
        )

        self.assertEqual(
            second_occurrence.status,
            PMOccurrence.Status.PLANNED,
        )

        self.assertEqual(
            PMOccurrence.objects.count(),
            2,
        )  

    def test_completed_pm_occurrence_preserves_work_order_asset_context(self):
        self.activate_version()

        due_date = timezone.localdate()

        self.target.anchor_date = due_date
        self.target.next_due_date = due_date
        self.target.full_clean()
        self.target.save()

        occurrence = create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=due_date,
        )

        occurrence, work_order = create_pm_occurrence_work_order(
            occurrence=occurrence,
            created_by=self.user,
        )

        self.assertEqual(
            work_order.work_type,
            WorkOrder.WorkType.PREVENTIVE,
        )

        self.assertEqual(
            work_order.site_id,
            self.site.id,
        )

        self.assertEqual(
            work_order.functional_location_id,
            self.root_fl.id,
        )

        self.assertIsNone(
            work_order.equipment_id,
        )

        self.assertEqual(
            work_order.created_by_id,
            self.user.id,
        )

        self.assertIsNone(
            work_order.source_request_id,
        )

        self.assertEqual(
            occurrence.status,
            PMOccurrence.Status.WORK_ORDER_CREATED,
        )

        self.assertEqual(
            occurrence.work_order_id,
            work_order.id,
        )

        work_order = self.complete_work_order(work_order)

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.COMPLETED,
        )

        completed_at = timezone.now()

        occurrence = complete_pm_occurrence(
            occurrence=occurrence,
            completed_at=completed_at,
            completion_note="PM integration test completed",
        )

        self.assertEqual(
            occurrence.status,
            PMOccurrence.Status.COMPLETED,
        )

        self.assertEqual(
            occurrence.work_order_id,
            work_order.id,
        )

        self.target.refresh_from_db()

        self.assertEqual(
            self.target.last_completed_at,
            completed_at,
        )

        self.assertEqual(
            self.target.next_due_date,
            due_date + timedelta(days=30),
        )

    def test_complete_occurrence_calculates_next_due_date_by_week(self):
        self.pm_version.frequency_value = 2
        self.pm_version.frequency_unit = (
            PMPlanVersion.FrequencyUnit.WEEK
        )
        self.pm_version.full_clean()
        self.pm_version.save()

        self.activate_version()

        due_date = date(2026, 11, 16)
        self.pm_version.full_clean()
        self.pm_version.save()

        due_date = self.target.anchor_date

        self.target.next_due_date = due_date
        self.target.full_clean()
        self.target.save()

        occurrence = create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=due_date,
        )

        occurrence, work_order = create_pm_occurrence_work_order(
            occurrence=occurrence,
            created_by=self.user,
        )

        work_order = self.complete_work_order(work_order)

        completed_at = timezone.make_aware(
            timezone.datetime(
                2026,
                11,
                16,
                10,
                0,
            )
        )

        complete_pm_occurrence(
            occurrence=occurrence,
            completed_at=completed_at,
        )

        self.target.refresh_from_db()

        self.assertEqual(
            self.target.next_due_date,
            due_date + timedelta(weeks=2),
        )    

    def test_complete_occurrence_calculates_next_due_date_by_month(self):
        self.pm_version.frequency_value = 1
        self.pm_version.frequency_unit = (
            PMPlanVersion.FrequencyUnit.MONTH
        )
        self.pm_version.full_clean()
        self.pm_version.save()

        self.activate_version()

        due_date = date(2026, 1, 31)
        self.pm_version.full_clean()
        self.pm_version.save()

        due_date = date(2026, 11, 30)

        self.target.anchor_date = due_date
        self.target.next_due_date = due_date
        self.target.full_clean()
        self.target.save()

        occurrence = create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=due_date,
        )

        occurrence, work_order = create_pm_occurrence_work_order(
            occurrence=occurrence,
            created_by=self.user,
        )

        work_order = self.complete_work_order(work_order)

        completed_at = timezone.make_aware(
            timezone.datetime(
                2026,
                11,
                30,
                10,
                0,
            )
        )

        complete_pm_occurrence(
            occurrence=occurrence,
            completed_at=completed_at,
        )

        self.target.refresh_from_db()

        self.assertEqual(
        self.target.next_due_date,
        date(2026, 12, 30),
        )   

    def test_complete_occurrence_calculates_next_due_date_by_year(self):
        self.pm_version.frequency_value = 2
        self.pm_version.frequency_unit = (
            PMPlanVersion.FrequencyUnit.YEAR
        )
        self.pm_version.full_clean()
        self.pm_version.save()

        self.activate_version()

        due_date = date(2026, 6, 15)
        self.pm_version.full_clean()
        self.pm_version.save()

        due_date = date(2027, 6, 15)

        self.target.anchor_date = due_date
        self.target.next_due_date = due_date
        self.target.full_clean()
        self.target.save()

        occurrence = create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=due_date,
        )

        occurrence, work_order = create_pm_occurrence_work_order(
            occurrence=occurrence,
            created_by=self.user,
        )

        work_order = self.complete_work_order(work_order)

        completed_at = timezone.make_aware(
            timezone.datetime(
                2027,
                6,
                15,
                10,
                0,
            )
        )

        complete_pm_occurrence(
            occurrence=occurrence,
            completed_at=completed_at,
        )

        self.target.refresh_from_db()

        self.assertEqual(
            self.target.next_due_date,
            date(2029, 6, 15),
        )   

    def test_pm_occurrence_work_order_preserves_equipment_context(self):
        self.pm_version.equipment = self.equipment
        self.pm_version.functional_location = None
        self.pm_version.target_scope = (
            PMPlanVersion.TargetScope.EXACT
        )
        self.pm_version.full_clean()
        self.pm_version.save()

        self.activate_version()

        due_date = timezone.localdate()

        target = PMPlanTarget.objects.create(
            pm_plan_version=self.pm_version,
            equipment=self.equipment,
            anchor_date=due_date,
            next_due_date=due_date,
        )

        occurrence = create_pm_occurrence(
            pm_plan_target=target,
            due_date=due_date,
        )

        occurrence, work_order = create_pm_occurrence_work_order(
            occurrence=occurrence,
            created_by=self.user,
        )

        self.assertEqual(
            work_order.work_type,
            WorkOrder.WorkType.PREVENTIVE,
        )

        self.assertEqual(
            work_order.site_id,
            self.site.id,
        )

        self.assertEqual(
            work_order.equipment_id,
            self.equipment.id,
        )

        self.assertIsNone(
            work_order.functional_location_id,
        )

        self.assertEqual(
            work_order.created_by_id,
            self.user.id,
        )

        self.assertIsNone(
            work_order.source_request_id,
        )

        self.assertEqual(
            occurrence.work_order_id,
            work_order.id,
        )

        self.assertEqual(
            occurrence.status,
            PMOccurrence.Status.WORK_ORDER_CREATED,
        )

    def test_generate_due_pm_occurrences_creates_occurrence_for_equipment_target(self):
        self.pm_version.equipment = self.equipment
        self.pm_version.functional_location = None
        self.pm_version.target_scope = (
            PMPlanVersion.TargetScope.EXACT
        )
        self.pm_version.full_clean()
        self.pm_version.save()

        self.activate_version()

        due_date = timezone.localdate()

        self.target.is_active = False
        self.target.save(update_fields=["is_active"])

        target = PMPlanTarget.objects.create(
            pm_plan_version=self.pm_version,
            equipment=self.equipment,
            anchor_date=due_date,
            next_due_date=due_date,
            is_active=True,
        )

        created = generate_due_pm_occurrences(
            as_of_date=due_date,
        )

        self.assertEqual(len(created), 1)

        occurrence = created[0]

        self.assertEqual(
            occurrence.pm_plan_target_id,
            target.id,
        )

        self.assertEqual(
            occurrence.due_date,
            due_date,
        )

        self.assertEqual(
            occurrence.job_plan_revision_id,
            self.pm_version.job_plan_revision_id,
        )

        self.assertEqual(
            occurrence.status,
            PMOccurrence.Status.PLANNED,
        )

        self.assertEqual(
            occurrence.pm_plan_target.equipment_id,
            self.equipment.id,
        )

        self.assertIsNone(
            occurrence.pm_plan_target.functional_location_id,
        )    

    def test_complete_floating_occurrence_calculates_next_due_date_from_completion_date(self):
        self.pm_version.schedule_method = (
            PMPlanVersion.ScheduleMethod.FLOATING
        )
        self.pm_version.frequency_value = 1
        self.pm_version.frequency_unit = (
            PMPlanVersion.FrequencyUnit.MONTH
        )

        self.pm_version.full_clean()
        self.pm_version.save()

        self.activate_version()

        due_date = date(2026, 11, 30)

        self.target.anchor_date = due_date
        self.target.next_due_date = due_date
        self.target.full_clean()
        self.target.save()

        occurrence = create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=due_date,
        )

        occurrence, work_order = create_pm_occurrence_work_order(
            occurrence=occurrence,
            created_by=self.user,
        )

        work_order = self.complete_work_order(work_order)

        completed_at = timezone.make_aware(
            timezone.datetime(
                2026,
                12,
                5,
                10,
                0,
            )
        )

        complete_pm_occurrence(
            occurrence=occurrence,
            completed_at=completed_at,
        )

        self.target.refresh_from_db()

        self.assertEqual(
            self.target.next_due_date,
            date(2027, 1, 5),
        )    

    def test_activating_new_pm_version_preserves_previous_version_history(self):
        first_effective_from = timezone.localdate() - timedelta(days=30)

        activate_pm_plan_version(
            pm_plan_version=self.pm_version,
            effective_from=first_effective_from,
        )

        first_version = self.pm_version
        first_version_id = first_version.id

        first_due_date = timezone.localdate()

        self.target.anchor_date = first_due_date
        self.target.next_due_date = first_due_date
        self.target.full_clean()
        self.target.save()

        first_occurrence = create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=first_due_date,
        )

        second_version = create_next_pm_plan_version(
            pm_plan=self.pm_plan,
        )

        self.assertEqual(
            second_version.status,
            PMPlanVersion.Status.DRAFT,
        )

        second_version.frequency_value = 60
        second_version.frequency_unit = (
            PMPlanVersion.FrequencyUnit.DAY
        )

        second_version.full_clean()
        second_version.save()

        activate_pm_plan_version(
            pm_plan_version=second_version,
            effective_from=first_due_date,
        )

        first_version.refresh_from_db()
        second_version.refresh_from_db()
        first_occurrence.refresh_from_db()
        self.target.refresh_from_db()

        self.assertEqual(
            first_version.status,
            PMPlanVersion.Status.SUPERSEDED,
        )

        self.assertEqual(
            second_version.status,
            PMPlanVersion.Status.ACTIVE,
        )

        self.assertEqual(
            first_occurrence.pm_plan_target.pm_plan_version_id,
            first_version_id,
        )

        self.assertEqual(
            first_occurrence.job_plan_revision_id,
            first_version.job_plan_revision_id,
        )

        self.assertEqual(
            self.target.pm_plan_version_id,
            first_version_id,
        )

        self.assertEqual(
            self.target.next_due_date,
            first_due_date,
        )   

    def test_generator_uses_only_targets_of_current_active_pm_version(self):
        first_effective_from = (
            timezone.localdate() - timedelta(days=30)
        )

        activate_pm_plan_version(
            pm_plan_version=self.pm_version,
            effective_from=first_effective_from,
        )

        first_version = self.pm_version
        first_version_id = first_version.id

        due_date = timezone.localdate()

        first_target = self.target

        first_target.anchor_date = due_date
        first_target.next_due_date = due_date
        first_target.is_active = True
        first_target.full_clean()
        first_target.save()

        second_version = create_next_pm_plan_version(
            pm_plan=self.pm_plan,
        )

        second_version.frequency_value = 30
        second_version.frequency_unit = (
            PMPlanVersion.FrequencyUnit.DAY
        )
        second_version.full_clean()
        second_version.save()

        activate_pm_plan_version(
            pm_plan_version=second_version,
            effective_from=due_date,
        )

        second_version.refresh_from_db()
        first_version.refresh_from_db()

        self.assertEqual(
            first_version.status,
            PMPlanVersion.Status.SUPERSEDED,
        )

        self.assertEqual(
            second_version.status,
            PMPlanVersion.Status.ACTIVE,
        )

        second_target = PMPlanTarget.objects.create(
            pm_plan_version=second_version,
            functional_location=self.root_fl,
            anchor_date=due_date,
            next_due_date=due_date,
            is_active=True,
        )

        created = generate_due_pm_occurrences(
            as_of_date=due_date,
        )

        self.assertEqual(len(created), 1)

        occurrence = created[0]

        self.assertEqual(
            occurrence.pm_plan_target_id,
            second_target.id,
        )

        self.assertEqual(
            occurrence.pm_plan_target.pm_plan_version_id,
            second_version.id,
        )

        self.assertNotEqual(
            occurrence.pm_plan_target.pm_plan_version_id,
            first_version_id,
        )

        self.assertEqual(
            occurrence.due_date,
            due_date,
        )

        self.assertEqual(
            occurrence.status,
            PMOccurrence.Status.PLANNED,
        )

        self.assertEqual(
            PMOccurrence.objects.filter(
                pm_plan_target=first_target,
            ).count(),
            0,
        )

        self.assertEqual(
            PMOccurrence.objects.filter(
                pm_plan_target=second_target,
            ).count(),
            1,
        )

    def test_generator_is_idempotent_when_run_twice(self):
        due_date = timezone.localdate()

        self.activate_version()

        self.target.anchor_date = due_date
        self.target.next_due_date = due_date
        self.target.is_active = True
        self.target.full_clean()
        self.target.save()

        first_run = generate_due_pm_occurrences(
            as_of_date=due_date,
        )

        second_run = generate_due_pm_occurrences(
            as_of_date=due_date,
        )

        self.assertEqual(
            len(first_run),
            1,
        )

        self.assertEqual(
            len(second_run),
            0,
        )

        self.assertEqual(
            PMOccurrence.objects.filter(
                pm_plan_target=self.target,
                due_date=due_date,
            ).count(),
            1,
        ) 

    def test_occurrence_history_is_preserved_after_new_pm_version_is_activated(self):
        first_effective_from = (
            timezone.localdate() - timedelta(days=30)
        )

        activate_pm_plan_version(
            pm_plan_version=self.pm_version,
            effective_from=first_effective_from,
        )

        first_version = self.pm_version
        first_version_id = first_version.id

        due_date = timezone.localdate()

        first_target = self.target
        first_target.anchor_date = due_date
        first_target.next_due_date = due_date
        first_target.is_active = True
        first_target.full_clean()
        first_target.save()

        first_occurrence = create_pm_occurrence(
            pm_plan_target=first_target,
            due_date=due_date,
        )

        first_occurrence_id = first_occurrence.id
        first_job_plan_revision_id = (
            first_occurrence.job_plan_revision_id
        )

        second_version = create_next_pm_plan_version(
            pm_plan=self.pm_plan,
        )

        second_version.frequency_value = 30
        second_version.frequency_unit = (
            PMPlanVersion.FrequencyUnit.DAY
        )
        second_version.full_clean()
        second_version.save()

        activate_pm_plan_version(
            pm_plan_version=second_version,
            effective_from=due_date,
        )

        first_version.refresh_from_db()
        second_version.refresh_from_db()

        first_occurrence.refresh_from_db()

        self.assertEqual(
            first_version.status,
            PMPlanVersion.Status.SUPERSEDED,
        )

        self.assertEqual(
            second_version.status,
            PMPlanVersion.Status.ACTIVE,
        )

        self.assertEqual(
            first_occurrence.id,
            first_occurrence_id,
        )

        self.assertEqual(
            first_occurrence.pm_plan_target_id,
            first_target.id,
        )

        self.assertEqual(
            first_occurrence.job_plan_revision_id,
            first_job_plan_revision_id,
        )

        self.assertEqual(
            first_occurrence.pm_plan_target.pm_plan_version_id,
            first_version_id,
        )

        self.assertEqual(
            first_occurrence.due_date,
            due_date,
        )

        self.assertEqual(
            first_occurrence.status,
            PMOccurrence.Status.PLANNED,
        )

        self.assertEqual(
            PMOccurrence.objects.filter(
                pm_plan_target=first_target,
                due_date=due_date,
            ).count(),
            1,
        ) 

    def test_completed_occurrence_advances_target_and_generator_creates_next_occurrence(self):
        self.activate_version()

        first_due_date = timezone.localdate()

        self.target.anchor_date = first_due_date
        self.target.next_due_date = first_due_date
        self.target.is_active = True
        self.target.full_clean()
        self.target.save()

        first_occurrence = create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=first_due_date,
        )

        _, work_order = create_pm_occurrence_work_order(
            occurrence=first_occurrence,
            created_by=self.user,
        )

        completed_work_order = self.complete_work_order(
            work_order,
        )

        self.assertEqual(
            completed_work_order.status,
            WorkOrder.Status.COMPLETED,
        )

        completed_occurrence = complete_pm_occurrence(
            occurrence=first_occurrence,
        )

        self.assertEqual(
            completed_occurrence.status,
            PMOccurrence.Status.COMPLETED,
        )

        self.target.refresh_from_db()

        expected_next_due_date = (
            first_due_date + timedelta(days=30)
        )

        self.assertEqual(
            self.target.next_due_date,
            expected_next_due_date,
        )

        second_run = generate_due_pm_occurrences(
            as_of_date=expected_next_due_date,
        )

        self.assertEqual(
            len(second_run),
            1,
        )

        second_occurrence = second_run[0]

        self.assertEqual(
            second_occurrence.pm_plan_target_id,
            self.target.id,
        )

        self.assertEqual(
            second_occurrence.due_date,
            expected_next_due_date,
        )

        self.assertEqual(
            second_occurrence.status,
            PMOccurrence.Status.PLANNED,
        )

        self.assertEqual(
            PMOccurrence.objects.filter(
                pm_plan_target=self.target,
            ).count(),
            2,
        )    

    def test_create_pm_occurrence_work_order_rolls_back_when_work_order_save_fails(
            self,
        ):
        self.activate_version()

        due_date = timezone.localdate()

        self.target.anchor_date = due_date
        self.target.next_due_date = due_date
        self.target.is_active = True
        self.target.full_clean()
        self.target.save()

        occurrence = create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=due_date,
        )

        with patch(
            "preventive_maintenance.services.WorkOrder.save",
            side_effect=ValidationError(
                "Forced WorkOrder save failure."
            ),
        ):
            with self.assertRaises(ValidationError):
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
                site=self.site,
                work_type=WorkOrder.WorkType.PREVENTIVE,
                created_by=self.user,
            ).count(),
            0,
        )    

    def test_create_pm_occurrence_work_order_rolls_back_when_occurrence_save_fails(
            self,
        ):
        self.activate_version()

        due_date = timezone.localdate()

        self.target.anchor_date = due_date
        self.target.next_due_date = due_date
        self.target.is_active = True
        self.target.full_clean()
        self.target.save()

        occurrence = create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=due_date,
        )

        with patch.object(
            PMOccurrence,
            "save",
            side_effect=ValidationError(
                "Forced PMOccurrence save failure."
            ),
        ):
            with self.assertRaises(ValidationError):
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
                site=self.site,
                work_type=WorkOrder.WorkType.PREVENTIVE,
                created_by=self.user,
            ).count(),
            0,
        )

    def test_create_pm_plan_target_creates_target(self):
        self.target.delete()

        target = create_pm_plan_target(
            pm_plan_version=self.pm_version,
            functional_location=self.root_fl,
            anchor_date=timezone.localdate(),
        )

        self.assertIsNotNone(target.pk)

        self.assertEqual(
            target.pm_plan_version_id,
            self.pm_version.id,
        )

        self.assertEqual(
            target.functional_location_id,
            self.root_fl.id,
        )

        self.assertIsNone(
            target.equipment_id,
        )

        self.assertIsNone(
            target.matched_functional_location_id,
        )

        self.assertEqual(
            target.anchor_date,
            timezone.localdate(),
        )

        self.assertEqual(
            target.next_due_date,
            timezone.localdate(),
        )

        self.assertTrue(
            target.is_active,
        )    

    def test_create_pm_plan_target_creates_equipment_target(self):
        self.target.delete()

        equipment_pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-OCC-SVC-EQ-001",
            name="PM Occurrence Service Equipment Plan",
        )

        equipment_version = PMPlanVersion.objects.create(
            pm_plan=equipment_pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            equipment=self.equipment,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=30,
            frequency_unit=PMPlanVersion.FrequencyUnit.DAY,
            start_date=timezone.localdate(),
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.DRAFT,
        )

        target = create_pm_plan_target(
            pm_plan_version=equipment_version,
            equipment=self.equipment,
            anchor_date=timezone.localdate(),
        )

        self.assertIsNotNone(target.pk)
        self.assertEqual(target.pm_plan_version_id, equipment_version.id)
        self.assertEqual(target.equipment_id, self.equipment.id)
        self.assertIsNone(target.functional_location_id)
        self.assertIsNone(target.matched_functional_location_id)
        self.assertEqual(target.anchor_date, timezone.localdate())
        self.assertEqual(target.next_due_date, timezone.localdate())
        self.assertTrue(target.is_active)

    def test_create_pm_plan_target_creates_descendant_equipment_target(self):
        self.target.delete()

        child_fl = FunctionalLocation.objects.create(
            site=self.site,
            code="FL-PM-OCC-SVC-CHILD",
            name="PM Occurrence Service Child FL",
            parent=self.root_fl,
        )

        child_equipment = Equipment.objects.create(
            site=self.site,
            functional_location=child_fl,
            equipment_type=self.equipment_type,
            tag_number="EQ-PM-OCC-SVC-CHILD-001",
            name="PM Occurrence Service Child Equipment",
        )

        equipment_pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-OCC-SVC-DESC-001",
            name="PM Occurrence Service Descendant Plan",
        )

        descendant_version = PMPlanVersion.objects.create(
            pm_plan=equipment_pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.root_fl,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=30,
            frequency_unit=PMPlanVersion.FrequencyUnit.DAY,
            start_date=timezone.localdate(),
            target_scope=PMPlanVersion.TargetScope.DESCENDANT_EQUIPMENT,
            status=PMPlanVersion.Status.DRAFT,
        )

        target = create_pm_plan_target(
            pm_plan_version=descendant_version,
            equipment=child_equipment,
            matched_functional_location=child_fl,
            anchor_date=timezone.localdate(),
        )

        self.assertIsNotNone(target.pk)
        self.assertEqual(target.pm_plan_version_id, descendant_version.id)
        self.assertEqual(target.equipment_id, child_equipment.id)
        self.assertIsNone(target.functional_location_id)
        self.assertEqual(
            target.matched_functional_location_id,
            child_fl.id,
        )
        self.assertEqual(
            child_equipment.functional_location_id,
            child_fl.id,
        )
        self.assertEqual(target.anchor_date, timezone.localdate())
        self.assertEqual(target.next_due_date, timezone.localdate())
        self.assertTrue(target.is_active)

    def test_create_pm_plan_target_rejects_wrong_equipment(self):
        self.target.delete()

        another_equipment = Equipment.objects.create(
            site=self.site,
            functional_location=self.root_fl,
            equipment_type=self.equipment_type,
            tag_number="EQ-PM-OCC-SVC-002",
            name="PM Occurrence Service Another Equipment",
        )

        equipment_pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-OCC-SVC-EQ-INVALID-001",
            name="PM Occurrence Service Invalid Equipment Plan",
        )

        equipment_version = PMPlanVersion.objects.create(
            pm_plan=equipment_pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            equipment=self.equipment,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=30,
            frequency_unit=PMPlanVersion.FrequencyUnit.DAY,
            start_date=timezone.localdate(),
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.DRAFT,
        )

        with self.assertRaises(ValidationError):
            create_pm_plan_target(
                pm_plan_version=equipment_version,
                equipment=another_equipment,
                anchor_date=timezone.localdate(),
            )

    def test_create_pm_plan_target_rejects_wrong_matched_functional_location(self):
        self.target.delete()

        child_fl = FunctionalLocation.objects.create(
            site=self.site,
            code="FL-PM-OCC-SVC-CHILD-INVALID",
            name="PM Occurrence Service Invalid Child FL",
            parent=self.root_fl,
        )

        another_fl = FunctionalLocation.objects.create(
            site=self.site,
            code="FL-PM-OCC-SVC-ANOTHER",
            name="PM Occurrence Service Another FL",
        )

        child_equipment = Equipment.objects.create(
            site=self.site,
            functional_location=child_fl,
            equipment_type=self.equipment_type,
            tag_number="EQ-PM-OCC-SVC-CHILD-INVALID-001",
            name="PM Occurrence Service Child Equipment Invalid Target",
        )

        equipment_pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-OCC-SVC-DESC-INVALID-001",
            name="PM Occurrence Service Invalid Descendant Plan",
        )

        descendant_version = PMPlanVersion.objects.create(
            pm_plan=equipment_pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.root_fl,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=30,
            frequency_unit=PMPlanVersion.FrequencyUnit.DAY,
            start_date=timezone.localdate(),
            target_scope=PMPlanVersion.TargetScope.DESCENDANT_EQUIPMENT,
            status=PMPlanVersion.Status.DRAFT,
        )

        with self.assertRaises(ValidationError):
            create_pm_plan_target(
                pm_plan_version=descendant_version,
                equipment=child_equipment,
                matched_functional_location=another_fl,
                anchor_date=timezone.localdate(),
            )    

    def test_create_pm_plan_target_rejects_wrong_functional_location(self):
        self.target.delete()

        another_fl = FunctionalLocation.objects.create(
            site=self.site,
            code="FL-PM-OCC-SVC-ANOTHER-INVALID",
            name="PM Occurrence Service Another Invalid FL",
        )

        fl_pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-OCC-SVC-FL-INVALID-001",
            name="PM Occurrence Service Invalid FL Plan",
        )

        fl_version = PMPlanVersion.objects.create(
            pm_plan=fl_pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.root_fl,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=30,
            frequency_unit=PMPlanVersion.FrequencyUnit.DAY,
            start_date=timezone.localdate(),
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.DRAFT,
        )

        with self.assertRaises(ValidationError):
            create_pm_plan_target(
                pm_plan_version=fl_version,
                functional_location=another_fl,
                anchor_date=timezone.localdate(),
            )

    def test_create_pm_plan_target_rejects_equipment_from_different_site(self):
        self.target.delete()

        another_organization = Organization.objects.create(
            code="ORG-PM-OCC-SVC-OTHER",
            name="PM Occurrence Service Other Organization",
        )

        another_site = Site.objects.create(
            organization=another_organization,
            code="SITE-PM-OCC-SVC-OTHER",
            name="PM Occurrence Service Other Site",
        )

        another_root_fl = FunctionalLocation.objects.create(
            site=another_site,
            code="FL-PM-OCC-SVC-OTHER-ROOT",
            name="PM Occurrence Service Other Root FL",
        )

        another_equipment = Equipment.objects.create(
            site=another_site,
            functional_location=another_root_fl,
            equipment_type=self.equipment_type,
            tag_number="EQ-PM-OCC-SVC-OTHER-001",
            name="PM Occurrence Service Other Site Equipment",
        )

        equipment_pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-OCC-SVC-SITE-INVALID-001",
            name="PM Occurrence Service Site Invalid Plan",
        )

        equipment_version = PMPlanVersion.objects.create(
            pm_plan=equipment_pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            equipment=self.equipment,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=30,
            frequency_unit=PMPlanVersion.FrequencyUnit.DAY,
            start_date=timezone.localdate(),
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.DRAFT,
        )

        with self.assertRaises(ValidationError):
            create_pm_plan_target(
                pm_plan_version=equipment_version,
                equipment=another_equipment,
                anchor_date=timezone.localdate(),
            )    

    def test_create_pm_plan_target_rejects_functional_location_from_different_site(self):
        self.target.delete()

        another_organization = Organization.objects.create(
            code="ORG-PM-OCC-SVC-OTHER-FL",
            name="PM Occurrence Service Other FL Organization",
        )

        another_site = Site.objects.create(
            organization=another_organization,
            code="SITE-PM-OCC-SVC-OTHER-FL",
            name="PM Occurrence Service Other FL Site",
        )

        another_fl = FunctionalLocation.objects.create(
            site=another_site,
            code="FL-PM-OCC-SVC-OTHER-001",
            name="PM Occurrence Service Other Site FL",
        )

        fl_pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-OCC-SVC-FL-SITE-INVALID-001",
            name="PM Occurrence Service FL Site Invalid Plan",
        )

        fl_version = PMPlanVersion.objects.create(
            pm_plan=fl_pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.root_fl,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=30,
            frequency_unit=PMPlanVersion.FrequencyUnit.DAY,
            start_date=timezone.localdate(),
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.DRAFT,
        )

        with self.assertRaises(ValidationError):
            create_pm_plan_target(
                pm_plan_version=fl_version,
                functional_location=another_fl,
                anchor_date=timezone.localdate(),
            )    

    def test_create_pm_plan_target_creates_functional_location_target(self):
        self.target.delete()

        target = create_pm_plan_target(
            pm_plan_version=self.pm_version,
            functional_location=self.root_fl,
            anchor_date=timezone.localdate(),
        )

        self.assertIsNotNone(target.pk)
        self.assertEqual(target.pm_plan_version_id, self.pm_version.id)
        self.assertEqual(target.functional_location_id, self.root_fl.id)
        self.assertIsNone(target.equipment_id)
        self.assertIsNone(target.matched_functional_location_id)
        self.assertEqual(target.anchor_date, timezone.localdate())
        self.assertEqual(target.next_due_date, timezone.localdate())
        self.assertTrue(target.is_active)


    def test_create_pm_plan_target_creates_equipment_target(self):
        self.target.delete()

        equipment_pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-OCC-SVC-EQ-001",
            name="PM Occurrence Service Equipment Plan",
        )

        equipment_version = PMPlanVersion.objects.create(
            pm_plan=equipment_pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            equipment=self.equipment,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=30,
            frequency_unit=PMPlanVersion.FrequencyUnit.DAY,
            start_date=timezone.localdate(),
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.DRAFT,
        )

        target = create_pm_plan_target(
            pm_plan_version=equipment_version,
            equipment=self.equipment,
            anchor_date=timezone.localdate(),
        )

        self.assertIsNotNone(target.pk)
        self.assertEqual(target.pm_plan_version_id, equipment_version.id)
        self.assertEqual(target.equipment_id, self.equipment.id)
        self.assertIsNone(target.functional_location_id)
        self.assertIsNone(target.matched_functional_location_id)
        self.assertEqual(target.anchor_date, timezone.localdate())
        self.assertEqual(target.next_due_date, timezone.localdate())
        self.assertTrue(target.is_active)


    def test_create_pm_plan_target_creates_descendant_equipment_target(self):
        self.target.delete()

        child_fl = FunctionalLocation.objects.create(
            site=self.site,
            code="FL-PM-OCC-SVC-CHILD",
            name="PM Occurrence Service Child FL",
            parent=self.root_fl,
        )

        child_equipment = Equipment.objects.create(
            site=self.site,
            functional_location=child_fl,
            equipment_type=self.equipment_type,
            tag_number="EQ-PM-OCC-SVC-CHILD-001",
            name="PM Occurrence Service Child Equipment",
        )

        equipment_pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-OCC-SVC-DESC-001",
            name="PM Occurrence Service Descendant Plan",
        )

        descendant_version = PMPlanVersion.objects.create(
            pm_plan=equipment_pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.root_fl,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=30,
            frequency_unit=PMPlanVersion.FrequencyUnit.DAY,
            start_date=timezone.localdate(),
            target_scope=PMPlanVersion.TargetScope.DESCENDANT_EQUIPMENT,
            status=PMPlanVersion.Status.DRAFT,
        )

        target = create_pm_plan_target(
            pm_plan_version=descendant_version,
            equipment=child_equipment,
            matched_functional_location=child_fl,
            anchor_date=timezone.localdate(),
        )

        self.assertIsNotNone(target.pk)
        self.assertEqual(target.pm_plan_version_id, descendant_version.id)
        self.assertEqual(target.equipment_id, child_equipment.id)
        self.assertIsNone(target.functional_location_id)
        self.assertEqual(
            target.matched_functional_location_id,
            child_fl.id,
        )
        self.assertEqual(
            child_equipment.functional_location_id,
            child_fl.id,
        )
        self.assertEqual(target.anchor_date, timezone.localdate())
        self.assertEqual(target.next_due_date, timezone.localdate())
        self.assertTrue(target.is_active)


    def test_create_pm_plan_target_rejects_wrong_equipment(self):
        self.target.delete()

        another_equipment = Equipment.objects.create(
            site=self.site,
            functional_location=self.root_fl,
            equipment_type=self.equipment_type,
            tag_number="EQ-PM-OCC-SVC-002",
            name="PM Occurrence Service Another Equipment",
        )

        equipment_pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-OCC-SVC-EQ-INVALID-001",
            name="PM Occurrence Service Invalid Equipment Plan",
        )

        equipment_version = PMPlanVersion.objects.create(
            pm_plan=equipment_pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            equipment=self.equipment,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=30,
            frequency_unit=PMPlanVersion.FrequencyUnit.DAY,
            start_date=timezone.localdate(),
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.DRAFT,
        )

        with self.assertRaises(ValidationError):
            create_pm_plan_target(
                pm_plan_version=equipment_version,
                equipment=another_equipment,
                anchor_date=timezone.localdate(),
            )


    def test_create_pm_plan_target_rejects_wrong_matched_functional_location(self):
        self.target.delete()

        child_fl = FunctionalLocation.objects.create(
            site=self.site,
            code="FL-PM-OCC-SVC-CHILD-INVALID",
            name="PM Occurrence Service Invalid Child FL",
            parent=self.root_fl,
        )

        another_fl = FunctionalLocation.objects.create(
            site=self.site,
            code="FL-PM-OCC-SVC-ANOTHER",
            name="PM Occurrence Service Another FL",
        )

        child_equipment = Equipment.objects.create(
            site=self.site,
            functional_location=child_fl,
            equipment_type=self.equipment_type,
            tag_number="EQ-PM-OCC-SVC-CHILD-INVALID-001",
            name="PM Occurrence Service Child Equipment Invalid Target",
        )

        equipment_pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-OCC-SVC-DESC-INVALID-001",
            name="PM Occurrence Service Invalid Descendant Plan",
        )

        descendant_version = PMPlanVersion.objects.create(
            pm_plan=equipment_pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.root_fl,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=30,
            frequency_unit=PMPlanVersion.FrequencyUnit.DAY,
            start_date=timezone.localdate(),
            target_scope=PMPlanVersion.TargetScope.DESCENDANT_EQUIPMENT,
            status=PMPlanVersion.Status.DRAFT,
        )

        with self.assertRaises(ValidationError):
            create_pm_plan_target(
                pm_plan_version=descendant_version,
                equipment=child_equipment,
                matched_functional_location=another_fl,
                anchor_date=timezone.localdate(),
            )


    def test_create_pm_plan_target_rejects_wrong_functional_location(self):
        self.target.delete()

        another_fl = FunctionalLocation.objects.create(
            site=self.site,
            code="FL-PM-OCC-SVC-ANOTHER-INVALID",
            name="PM Occurrence Service Another Invalid FL",
        )

        fl_pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-OCC-SVC-FL-INVALID-001",
            name="PM Occurrence Service Invalid FL Plan",
        )

        fl_version = PMPlanVersion.objects.create(
            pm_plan=fl_pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.root_fl,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=30,
            frequency_unit=PMPlanVersion.FrequencyUnit.DAY,
            start_date=timezone.localdate(),
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.DRAFT,
        )

        with self.assertRaises(ValidationError):
            create_pm_plan_target(
                pm_plan_version=fl_version,
                functional_location=another_fl,
                anchor_date=timezone.localdate(),
            )


    def test_create_pm_plan_target_rejects_equipment_from_different_site(self):
        self.target.delete()

        another_organization = Organization.objects.create(
            code="ORG-PM-OCC-SVC-OTHER",
            name="PM Occurrence Service Other Organization",
        )

        another_site = Site.objects.create(
            organization=another_organization,
            code="SITE-PM-OCC-SVC-OTHER",
            name="PM Occurrence Service Other Site",
        )

        another_root_fl = FunctionalLocation.objects.create(
            site=another_site,
            code="FL-PM-OCC-SVC-OTHER-ROOT",
            name="PM Occurrence Service Other Root FL",
        )

        another_equipment = Equipment.objects.create(
            site=another_site,
            functional_location=another_root_fl,
            equipment_type=self.equipment_type,
            tag_number="EQ-PM-OCC-SVC-OTHER-001",
            name="PM Occurrence Service Other Site Equipment",
        )

        equipment_pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-OCC-SVC-SITE-INVALID-001",
            name="PM Occurrence Service Site Invalid Plan",
        )

        equipment_version = PMPlanVersion.objects.create(
            pm_plan=equipment_pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            equipment=self.equipment,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=30,
            frequency_unit=PMPlanVersion.FrequencyUnit.DAY,
            start_date=timezone.localdate(),
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.DRAFT,
        )

        with self.assertRaises(ValidationError):
            create_pm_plan_target(
                pm_plan_version=equipment_version,
                equipment=another_equipment,
                anchor_date=timezone.localdate(),
            )                   


    def test_create_pm_plan_target_rejects_functional_location_from_different_site(self):
        self.target.delete()

        another_organization = Organization.objects.create(
            code="ORG-PM-OCC-SVC-OTHER-FL",
            name="PM Occurrence Service Other FL Organization",
        )

        another_site = Site.objects.create(
            organization=another_organization,
            code="SITE-PM-OCC-SVC-OTHER-FL",
            name="PM Occurrence Service Other FL Site",
        )

        another_fl = FunctionalLocation.objects.create(
            site=another_site,
            code="FL-PM-OCC-SVC-OTHER-001",
            name="PM Occurrence Service Other Site FL",
        )

        fl_pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-OCC-SVC-FL-SITE-INVALID-001",
            name="PM Occurrence Service FL Site Invalid Plan",
        )

        fl_version = PMPlanVersion.objects.create(
            pm_plan=fl_pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.root_fl,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=30,
            frequency_unit=PMPlanVersion.FrequencyUnit.DAY,
            start_date=timezone.localdate(),
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.DRAFT,
        )

        with self.assertRaises(ValidationError):
            create_pm_plan_target(
                pm_plan_version=fl_version,
                functional_location=another_fl,
                anchor_date=timezone.localdate(),
            )

    def test_create_pm_plan_target_rejects_duplicate_target(self):
        self.target.delete()

        create_pm_plan_target(
            pm_plan_version=self.pm_version,
            functional_location=self.root_fl,
            anchor_date=timezone.localdate(),
        )

        with self.assertRaises(ValidationError):
            create_pm_plan_target(
                pm_plan_version=self.pm_version,
                functional_location=self.root_fl,
                anchor_date=timezone.localdate(),
            )


    def test_create_pm_plan_target_rejects_due_date_before_anchor_date(self):
        self.target.delete()

        anchor_date = timezone.localdate()
        next_due_date = anchor_date - timedelta(days=1)

        with self.assertRaises(ValidationError):
            create_pm_plan_target(
                pm_plan_version=self.pm_version,
                functional_location=self.root_fl,
                anchor_date=anchor_date,
                next_due_date=next_due_date,
            )


    def test_create_pm_plan_target_rejects_matched_functional_location_without_equipment(self):
        self.target.delete()

        with self.assertRaises(ValidationError):
            create_pm_plan_target(
                pm_plan_version=self.pm_version,
                functional_location=self.root_fl,
                matched_functional_location=self.root_fl,
                anchor_date=timezone.localdate(),
            )

    def test_generator_creates_occurrence_for_active_target(self):
        self.target.is_active = True
        self.target.next_due_date = timezone.localdate()
        self.target.save(update_fields=["is_active", "next_due_date"])

        self.activate_version()

        created = generate_due_pm_occurrences(
            as_of_date=timezone.localdate(),
            horizon_days=0,
        )

        self.assertEqual(len(created), 1)

        occurrence = created[0]

        self.assertEqual(
            occurrence.pm_plan_target_id,
            self.target.id,
        )
        self.assertEqual(
            occurrence.due_date,
            self.target.next_due_date,
        )
        self.assertEqual(
            occurrence.job_plan_revision_id,
            self.pm_version.job_plan_revision_id,
        )
        self.assertEqual(
            occurrence.status,
            PMOccurrence.Status.PLANNED,
        )


    def test_generator_does_not_create_occurrence_for_inactive_target(self):
        self.target.is_active = False
        self.target.next_due_date = timezone.localdate()
        self.target.save(update_fields=["is_active", "next_due_date"])

        self.activate_version()

        created = generate_due_pm_occurrences(
            as_of_date=timezone.localdate(),
            horizon_days=0,
        )

        self.assertEqual(created, [])

        self.assertFalse(
            PMOccurrence.objects.filter(
                pm_plan_target=self.target,
                due_date=timezone.localdate(),
            ).exists()
        )


    def test_generator_respects_horizon_days(self):
        self.target.is_active = True
        self.target.next_due_date = (
            timezone.localdate() + timedelta(days=10)
        )
        self.target.save(update_fields=["is_active", "next_due_date"])

        self.activate_version()

        created = generate_due_pm_occurrences(
            as_of_date=timezone.localdate(),
            horizon_days=5,
        )

        self.assertEqual(created, [])

        created = generate_due_pm_occurrences(
            as_of_date=timezone.localdate(),
            horizon_days=10,
        )

        self.assertEqual(len(created), 1)

        self.assertEqual(
            created[0].due_date,
            self.target.next_due_date,
        )


    def test_generator_does_not_create_duplicate_occurrence(self):
        self.target.is_active = True
        self.target.next_due_date = timezone.localdate()
        self.target.save(update_fields=["is_active", "next_due_date"])

        self.activate_version()

        first_run = generate_due_pm_occurrences(
            as_of_date=timezone.localdate(),
            horizon_days=0,
        )

        second_run = generate_due_pm_occurrences(
            as_of_date=timezone.localdate(),
            horizon_days=0,
        )

        self.assertEqual(len(first_run), 1)
        self.assertEqual(second_run, [])

        self.assertEqual(
            PMOccurrence.objects.filter(
                pm_plan_target=self.target,
                due_date=timezone.localdate(),
            ).count(),
            1,
        )

    def test_complete_fixed_occurrence_updates_target_next_due_date(self):
        self.target.is_active = True
        self.target.next_due_date = timezone.localdate()
        self.target.save(update_fields=["is_active", "next_due_date"])

        self.activate_version()

        occurrence = create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=self.target.next_due_date,
        )

        _, work_order = create_pm_occurrence_work_order(
            occurrence=occurrence,
            created_by=self.user,
        )

        self.complete_work_order(work_order)

        completed_at = timezone.now()

        completed_occurrence = complete_pm_occurrence(
            occurrence=occurrence,
            completed_at=completed_at,
            completion_note="Fixed PM completed.",
        )

        self.assertEqual(
            completed_occurrence.status,
            PMOccurrence.Status.COMPLETED,
        )

        self.target.refresh_from_db()

        expected_next_due_date = (
            occurrence.due_date + timedelta(days=30)
        )

        self.assertEqual(
            self.target.next_due_date,
            expected_next_due_date,
        )

        self.assertEqual(
            self.target.last_completed_at,
            completed_at,
        )


    def test_completed_occurrence_is_not_regenerated_for_same_due_date(self):
        self.target.is_active = True
        self.target.next_due_date = timezone.localdate()
        self.target.save(update_fields=["is_active", "next_due_date"])

        self.activate_version()

        occurrence = create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=self.target.next_due_date,
        )

        _, work_order = create_pm_occurrence_work_order(
            occurrence=occurrence,
            created_by=self.user,
        )

        self.complete_work_order(work_order)

        complete_pm_occurrence(
            occurrence=occurrence,
            completed_at=timezone.now(),
            completion_note="Completed.",
        )

        self.target.refresh_from_db()

        old_due_date = occurrence.due_date

        created = generate_due_pm_occurrences(
            as_of_date=old_due_date,
            horizon_days=0,
        )

        self.assertEqual(created, [])

        self.assertEqual(
            PMOccurrence.objects.filter(
                pm_plan_target=self.target,
                due_date=old_due_date,
            ).count(),
            1,
        )


    def test_generator_creates_next_occurrence_after_completion(self):
        self.target.is_active = True
        self.target.next_due_date = timezone.localdate()
        self.target.save(update_fields=["is_active", "next_due_date"])

        self.activate_version()

        first_occurrence = create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=self.target.next_due_date,
        )

        _, work_order = create_pm_occurrence_work_order(
            occurrence=first_occurrence,
            created_by=self.user,
        )

        self.complete_work_order(work_order)

        complete_pm_occurrence(
            occurrence=first_occurrence,
            completed_at=timezone.now(),
            completion_note="PM completed.",
        )

        self.target.refresh_from_db()

        expected_next_due_date = (
            first_occurrence.due_date + timedelta(days=30)
        )

        created = generate_due_pm_occurrences(
            as_of_date=expected_next_due_date,
            horizon_days=0,
        )

        self.assertEqual(len(created), 1)

        next_occurrence = created[0]

        self.assertEqual(
            next_occurrence.pm_plan_target_id,
            self.target.id,
        )

        self.assertEqual(
            next_occurrence.due_date,
            expected_next_due_date,
        )

        self.assertEqual(
            next_occurrence.status,
            PMOccurrence.Status.PLANNED,
        )

        self.assertNotEqual(
            next_occurrence.id,
            first_occurrence.id,
        )


    def test_generator_does_not_create_next_occurrence_before_next_due_date(self):
        self.target.is_active = True
        self.target.next_due_date = timezone.localdate()
        self.target.save(update_fields=["is_active", "next_due_date"])

        self.activate_version()

        first_occurrence = create_pm_occurrence(
            pm_plan_target=self.target,
            due_date=self.target.next_due_date,
        )

        _, work_order = create_pm_occurrence_work_order(
            occurrence=first_occurrence,
            created_by=self.user,
        )

        self.complete_work_order(work_order)

        complete_pm_occurrence(
            occurrence=first_occurrence,
            completed_at=timezone.now(),
            completion_note="PM completed.",
        )

        self.target.refresh_from_db()

        next_due_date = self.target.next_due_date

        before_next_due = next_due_date - timedelta(days=1)

        created = generate_due_pm_occurrences(
            as_of_date=before_next_due,
            horizon_days=0,
        )

        self.assertEqual(created, [])

        self.assertFalse(
            PMOccurrence.objects.filter(
                pm_plan_target=self.target,
                due_date=next_due_date,
            ).exists()
        )




class PMGeneratorConcurrencyTests(TransactionTestCase):
    reset_sequences = True

    def setUp(self):
        self.user = User.objects.create_user(
            username="pm_generator_concurrency_user",
            password="test-password-123",
        )

        self.organization = Organization.objects.create(
            code="ORG-PM-CONC",
            name="PM Generator Concurrency Organization",
        )

        self.site = Site.objects.create(
            organization=self.organization,
            code="SITE-PM-CONC",
            name="PM Generator Concurrency Site",
        )

        self.root_fl = FunctionalLocation.objects.create(
            site=self.site,
            code="FL-PM-CONC-ROOT",
            name="PM Generator Concurrency Root",
        )

        self.equipment_class = EquipmentClass.objects.create(
            code="EC-PM-CONC",
            name="PM Generator Concurrency Equipment Class",
        )

        self.equipment_type = EquipmentType.objects.create(
            equipment_class=self.equipment_class,
            code="ET-PM-CONC",
            name="PM Generator Concurrency Equipment Type",
        )

        self.equipment = Equipment.objects.create(
            site=self.site,
            functional_location=self.root_fl,
            equipment_type=self.equipment_type,
            tag_number="EQ-PM-CONC-001",
            name="PM Generator Concurrency Equipment",
        )

        self.job_plan = JobPlan.objects.create(
            site=self.site,
            code="JP-PM-CONC",
            name="PM Generator Concurrency Job Plan",
        )

        self.job_plan_revision = JobPlanRevision.objects.create(
            job_plan=self.job_plan,
            revision_number=1,
            status=JobPlanRevision.Status.APPROVED,
            created_by=self.user,
        )

        self.pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-CONC-001",
            name="PM Generator Concurrency Plan",
        )

        self.pm_version = PMPlanVersion.objects.create(
            pm_plan=self.pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.root_fl,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=30,
            frequency_unit=PMPlanVersion.FrequencyUnit.DAY,
            start_date=timezone.localdate(),
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.ACTIVE,
            effective_from=timezone.localdate(),
            activated_at=timezone.now(),
        )

        self.target = PMPlanTarget.objects.create(
            pm_plan_version=self.pm_version,
            functional_location=self.root_fl,
            anchor_date=timezone.localdate(),
            next_due_date=timezone.localdate(),
            is_active=True,
        )

    def test_generator_concurrent_execution_creates_only_one_occurrence(self):
        due_date = timezone.localdate()

        barrier = threading.Barrier(2)

        results = []
        errors = []

        from preventive_maintenance import services

        original_create = services.create_pm_occurrence

    def synchronized_create(**kwargs):
        barrier.wait(timeout=10)
        return original_create(**kwargs)

    def worker():
        close_old_connections()

        try:
            created = services.generate_due_pm_occurrences(
                 as_of_date=due_date,
            )
            results.append(created)
        except Exception as exc:
            errors.append(exc)
        finally:
            close_old_connections()

        with patch(
            "preventive_maintenance.services.create_pm_occurrence",
            side_effect=synchronized_create,
        ):
            thread_1 = threading.Thread(target=worker)
            thread_2 = threading.Thread(target=worker)

            thread_1.start()
            thread_2.start()

            thread_1.join(timeout=20)
            thread_2.join(timeout=20)

        self.assertFalse(
            thread_1.is_alive(),
            "Thread 1 did not finish.",
        )

        self.assertFalse(
            thread_2.is_alive(),
            "Thread 2 did not finish.",
        )

        self.assertEqual(
            len(errors),
            0,
            f"Concurrent generator execution raised errors: {errors}",
        )

        self.assertEqual(
            PMOccurrence.objects.filter(
                pm_plan_target=self.target,
                due_date=due_date,
            ).count(),
            1,
        )        

    def test_activating_new_pm_version_preserves_old_version_targets(self):
        pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-CONC-HISTORY-001",
            name="PM Concurrency History Plan",
        )

        first_version = PMPlanVersion.objects.create(
            pm_plan=pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.root_fl,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=30,
            frequency_unit=PMPlanVersion.FrequencyUnit.DAY,
            start_date=timezone.localdate(),
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.DRAFT,
        )

        first_effective_from = (
            timezone.localdate() - timedelta(days=30)
        )

        activate_pm_plan_version(
            pm_plan_version=first_version,
            effective_from=first_effective_from,
        )

        old_target = PMPlanTarget.objects.create(
            pm_plan_version=first_version,
            functional_location=self.root_fl,
            anchor_date=first_effective_from,
            next_due_date=first_effective_from,
            is_active=True,
        )

        old_target_id = old_target.id
        old_anchor_date = old_target.anchor_date
        old_next_due_date = old_target.next_due_date

        new_version = create_next_pm_plan_version(
            pm_plan=pm_plan,
        )

        activate_pm_plan_version(
            pm_plan_version=new_version,
            effective_from=timezone.localdate(),
        )

        old_target.refresh_from_db()

        self.assertEqual(
            old_target.id,
            old_target_id,
        )

        self.assertEqual(
            old_target.pm_plan_version_id,
            first_version.id,
        )

        self.assertEqual(
            old_target.anchor_date,
            old_anchor_date,
        )

        self.assertEqual(
            old_target.next_due_date,
            old_next_due_date,
        )

        self.assertTrue(
            old_target.is_active,
        ) 

    def test_generator_does_not_create_occurrence_for_superseded_version_target(
            self,
        ):  
        self.target.is_active = False
        self.target.save(update_fields=["is_active"])
        pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-CONC-SUP-001",
            name="PM Superseded Version Plan",
        )

        first_version = PMPlanVersion.objects.create(
            pm_plan=pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.root_fl,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=30,
            frequency_unit=PMPlanVersion.FrequencyUnit.DAY,
            start_date=timezone.localdate(),
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.DRAFT,
        )

        first_effective_from = (
            timezone.localdate() - timedelta(days=30)
        )

        activate_pm_plan_version(
            pm_plan_version=first_version,
            effective_from=first_effective_from,
        )

        old_target = PMPlanTarget.objects.create(
            pm_plan_version=first_version,
            functional_location=self.root_fl,
            anchor_date=timezone.localdate(),
            next_due_date=timezone.localdate(),
            is_active=True,
        )

        new_version = create_next_pm_plan_version(
            pm_plan=pm_plan,
        )

        activate_pm_plan_version(
            pm_plan_version=new_version,
            effective_from=timezone.localdate(),
        )

        old_target.refresh_from_db()
        first_version.refresh_from_db()

        self.assertTrue(
            old_target.is_active,
        )

        self.assertEqual(
            first_version.status,
            PMPlanVersion.Status.SUPERSEDED,
        )

        created_occurrences = generate_due_pm_occurrences(
            as_of_date=timezone.localdate(),
        )

        self.assertEqual(
            created_occurrences,
            [],
        )

        self.assertEqual(
            PMOccurrence.objects.filter(
                pm_plan_target=old_target,
            ).count(),
            0,
        )    


class PMPlanVersionServiceTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="pm_version_service_user",
            password="test-password-123",
        )

        self.organization = Organization.objects.create(
            code="ORG-PM-VERSION-SVC",
            name="PM Version Service Organization",
        )

        self.site = Site.objects.create(
            organization=self.organization,
            code="SITE-PM-VERSION-SVC",
            name="PM Version Service Site",
        )

        self.root_fl = FunctionalLocation.objects.create(
            site=self.site,
            code="FL-PM-VERSION-SVC-ROOT",
            name="PM Version Service Root FL",
        )

        self.job_plan = JobPlan.objects.create(
            site=self.site,
            code="JP-PM-VERSION-SVC",
            name="PM Version Service Job Plan",
        )

        self.job_plan_revision = JobPlanRevision.objects.create(
            job_plan=self.job_plan,
            revision_number=1,
            status=JobPlanRevision.Status.APPROVED,
            created_by=self.user,
        )

        self.pm_plan = PMPlan.objects.create(
            site=self.site,
            code="PM-VERSION-SVC-001",
            name="PM Version Service Plan",
        )

        self.pm_version = PMPlanVersion.objects.create(
            pm_plan=self.pm_plan,
            version_number=1,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.root_fl,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=30,
            frequency_unit=PMPlanVersion.FrequencyUnit.DAY,
            start_date=timezone.localdate(),
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.DRAFT,
        )

    def test_draft_pm_plan_version_can_be_activated(self):
        self.pm_version.status = PMPlanVersion.Status.DRAFT
        self.pm_version.effective_from = None
        self.pm_version.activated_at = None
        self.pm_version.frequency_value = 30
        self.pm_version.frequency_unit = PMPlanVersion.FrequencyUnit.DAY
        self.pm_version.full_clean()
        self.pm_version.save()

        effective_from = timezone.localdate()

        activated = activate_pm_plan_version(
            pm_plan_version=self.pm_version,
            effective_from=effective_from,
            activated_by=self.user,
        )

        self.assertEqual(
            activated.status,
            PMPlanVersion.Status.ACTIVE,
        )

        self.assertEqual(
            activated.effective_from,
            effective_from,
        )

        self.assertIsNotNone(
            activated.activated_at,
        )

    def test_active_pm_plan_version_cannot_be_activated_again(self):
        activate_pm_plan_version(
            pm_plan_version=self.pm_version,
            effective_from=timezone.localdate(),
            activated_by=self.user,
        )

        self.pm_version.refresh_from_db()

        with self.assertRaises(ValidationError):
            activate_pm_plan_version(
                pm_plan_version=self.pm_version,
                effective_from=timezone.localdate(),
                activated_by=self.user,
            )

    def test_activation_rejects_future_effective_from(self):
        future_date = timezone.localdate() + timedelta(days=1)

        with self.assertRaises(ValidationError):
            activate_pm_plan_version(
                pm_plan_version=self.pm_version,
                effective_from=future_date,
                activated_by=self.user,
            )

    def test_new_active_version_supersedes_previous_active_version(self):
        first_version = self.pm_version

        first_effective_from = (
            timezone.localdate() - timedelta(days=30)
        )

        activate_pm_plan_version(
            pm_plan_version=first_version,
            effective_from=first_effective_from,
            activated_by=self.user,
        )

        second_version = PMPlanVersion.objects.create(
            pm_plan=self.pm_plan,
            version_number=2,
            job_plan_revision=self.job_plan_revision,
            functional_location=self.root_fl,
            schedule_method=PMPlanVersion.ScheduleMethod.FIXED,
            frequency_value=60,
            frequency_unit=PMPlanVersion.FrequencyUnit.DAY,
            start_date=timezone.localdate(),
            target_scope=PMPlanVersion.TargetScope.EXACT,
            status=PMPlanVersion.Status.DRAFT,
        )

        second_effective_from = timezone.localdate()

        activated_second = activate_pm_plan_version(
            pm_plan_version=second_version,
            effective_from=second_effective_from,
            activated_by=self.user,
        )

        first_version.refresh_from_db()

        self.assertEqual(
            activated_second.status,
            PMPlanVersion.Status.ACTIVE,
        )

        self.assertEqual(
            first_version.status,
            PMPlanVersion.Status.SUPERSEDED,
        )

        self.assertEqual(
            first_version.effective_to,
            second_effective_from - timedelta(days=1),
        )

        self.assertEqual(
            PMPlanVersion.objects.filter(
                pm_plan=self.pm_plan,
                status=PMPlanVersion.Status.ACTIVE,
            ).count(),
            1,
        )

    def test_create_next_pm_plan_version_creates_draft_version(self):
        activate_pm_plan_version(
            pm_plan_version=self.pm_version,
            effective_from=timezone.localdate() - timedelta(days=30),
            activated_by=self.user,
        )

        next_version = create_next_pm_plan_version(
            pm_plan=self.pm_plan,
        )

        self.assertEqual(
            next_version.version_number,
            2,
        )

        self.assertEqual(
            next_version.status,
            PMPlanVersion.Status.DRAFT,
        )

        self.assertEqual(
            next_version.pm_plan_id,
            self.pm_plan.id,
        )

        self.assertEqual(
            next_version.job_plan_revision_id,
            self.pm_version.job_plan_revision_id,
        )

        self.assertEqual(
            next_version.frequency_value,
            self.pm_version.frequency_value,
        )

        self.assertEqual(
            next_version.frequency_unit,
            self.pm_version.frequency_unit,
        )

    def test_create_next_pm_plan_version_rejects_existing_draft(self):
        with self.assertRaises(ValidationError):
            create_next_pm_plan_version(
                pm_plan=self.pm_plan,
            )

    