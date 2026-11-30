
from django.test import TestCase
from assets.models import (
    Equipment,
    EquipmentClass,
    EquipmentType,
    FunctionalLocation,
)
from maintenance.models import (
    WorkOrderTask,
    WorkOrderTaskTimeSegment,
    WorkOrderTaskExecutionReport,    
    WorkOrderTaskLaborEntry,
)
from .models import (
    WorkOrderTaskMaterialEntry,
    WorkOrderTaskToolEntry,
    WorkOrderTaskExternalServiceEntry,
    )
    
from decimal import Decimal
from taxonomy.models import TaxonomyCode
from identity.models import User, UserSiteAccess
from organization.models import Organization, Site
from work_orders.models import WorkOrder, WorkOrderStatusHistory
from django.core.exceptions import ValidationError
from maintenance.services import assign_task
from maintenance.services import create_work_order_task
from django.urls import reverse
from django.contrib.auth.models import Group, Permission
from django.contrib.auth import get_user_model
from django.test import TestCase

class WorkOrderTaskTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        Group.objects.get_or_create(
            name="Maintenance Technician"
        )
        cls.organization = Organization.objects.create(
            code="MT-TEST-ORG",
            name="Maintenance Test Organization",
        )

        cls.site = Site.objects.create(
            organization=cls.organization,
            code="MT-TEST-SITE",
            name="Maintenance Test Site",
        )

        cls.equipment_class = EquipmentClass.objects.create(
            code="MT-TEST-PUMP",
            name="Pump",
        )

        cls.equipment_type = EquipmentType.objects.create(
            equipment_class=cls.equipment_class,
            code="MT-TEST-CENTRIFUGAL",
            name="Centrifugal Pump",
        )

        cls.functional_location = FunctionalLocation.objects.create(
            site=cls.site,
            code="MT-FLOC-01",
            name="Maintenance Test Pump Area",
        )

        cls.equipment = Equipment.objects.create(
            site=cls.site,
            functional_location=cls.functional_location,
            equipment_type=cls.equipment_type,
            tag_number="MT-P-101",
            name="Maintenance Test Pump",
        )

        cls.user = User.objects.create_user(
            username="mt_test_user",
            password="test-password-123",
        )
        UserSiteAccess.objects.create(
            user=cls.user,
            site=cls.site,
            is_active=True,
        )
        permissions = Permission.objects.filter(
            content_type__app_label="maintenance",
            codename__in=[
                "assign_workordertask",
                "start_workordertask",
                "complete_workordertask",
                "skip_workordertask",
                "pause_workordertask",
            ],
        )

        cls.user.user_permissions.add(*permissions)
        cls.work_order = WorkOrder.objects.create(
            site=cls.site,
            equipment=cls.equipment,
            title="Maintenance Test Work Order",
            created_by=cls.user,
        )

    def test_task_assignment_creates_history(self):
        from maintenance.models import WorkOrderTaskAssignmentHistory
        from maintenance.services import assign_task

        technician_group = Group.objects.get(
            name="Maintenance Technician"
        )
        self.user.groups.add(technician_group)

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=19,
            title="تست ثبت تاریخچه تخصیص",
        )

        assign_task(
            task_id=task.id,
            technician=self.user,
            actor=self.user,
        )

        history = WorkOrderTaskAssignmentHistory.objects.get(
            task=task,
        )

        self.assertIsNone(history.previous_assignee)
        self.assertEqual(history.new_assignee, self.user)
        self.assertEqual(history.assigned_by, self.user)

    def test_task_is_created_with_not_started_status(self):
        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="بازرسی پمپ",
        )

        self.assertEqual(
            task.status,
            WorkOrderTask.Status.NOT_STARTED,
        )

    def test_completed_task_requires_completed_at(self):
        task = WorkOrderTask(
            work_order=self.work_order,
            sequence=1,
            title="تکمیل تعمیر پمپ",
            status=WorkOrderTask.Status.COMPLETED,
        )

        with self.assertRaises(ValidationError) as context:
            task.full_clean()

        self.assertIn("completed_at", context.exception.message_dict)    

    def test_actual_end_cannot_be_before_actual_start(self):
        from django.utils import timezone
        from datetime import timedelta

        start_time = timezone.now()

        task = WorkOrderTask(
            work_order=self.work_order,
            sequence=2,
            title="بررسی زمان فعالیت",
            actual_start=start_time,
            actual_end=start_time - timedelta(hours=1),
        )

        with self.assertRaises(ValidationError) as context:
            task.full_clean()

        self.assertIn("actual_end", context.exception.message_dict)    

    def test_task_can_be_started(self):
        from maintenance.services import change_task_status

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=3,
            title="شروع تعمیر پمپ",
        )

        result = change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.IN_PROGRESS,
            actor=self.user,
        )

        result.refresh_from_db()

        self.assertEqual(
            result.status,
            WorkOrderTask.Status.IN_PROGRESS,
        )
        self.assertIsNotNone(result.actual_start)
        self.assertEqual(result.assigned_to, self.user)  

    def test_task_can_be_completed(self):
        from maintenance.services import change_task_status

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=4,
            title="تکمیل تعمیر پمپ",
        )

        change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.IN_PROGRESS,
            actor=self.user,
        )

        result = change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.COMPLETED,
            actor=self.user,
            completion_note="تعمیر با موفقیت انجام شد.",
        )

        result.refresh_from_db()

        self.assertEqual(
            result.status,
            WorkOrderTask.Status.COMPLETED,
        )
        self.assertIsNotNone(result.actual_start)
        self.assertIsNotNone(result.actual_end)
        self.assertEqual(result.completed_by, self.user)
        self.assertIsNotNone(result.completed_at)
        self.assertEqual(
            result.completion_note,
            "تعمیر با موفقیت انجام شد.",
        )      


    def test_task_can_be_skipped_without_completion_fields(self):
        from maintenance.services import change_task_status

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=5,
            title="فعالیت قابل رد شدن",
        )

        result = change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.SKIPPED,
            actor=self.user,
            completion_note="این فعالیت به دلیل عدم نیاز رد شد.",
        )

        result.refresh_from_db()

        self.assertEqual(
            result.status,
            WorkOrderTask.Status.SKIPPED,
        )
        self.assertIsNone(result.completed_by)
        self.assertIsNone(result.completed_at)
        self.assertEqual(
            result.completion_note,
            "این فعالیت به دلیل عدم نیاز رد شد.",
        )


    def test_completed_task_cannot_be_started_again(self):
        from django.core.exceptions import ValidationError
        from maintenance.services import change_task_status

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=5,
            title="فعالیت تکمیل‌شده",
        )

        change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.IN_PROGRESS,
            actor=self.user,
        )

        change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.COMPLETED,
            actor=self.user,
        )

        with self.assertRaises(ValidationError):
            change_task_status(
                task_id=task.id,
                new_status=WorkOrderTask.Status.IN_PROGRESS,
                actor=self.user,
            )    

    def test_starting_task_does_not_change_existing_actual_start(self):
        from maintenance.services import change_task_status

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=6,
            title="فعالیت با زمان شروع",
        )

        first_result = change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.IN_PROGRESS,
            actor=self.user,
        )

        first_start = first_result.actual_start

        self.assertIsNotNone(first_start)

        task.refresh_from_db()

        self.assertEqual(task.actual_start, first_start)    

    def test_task_status_change_requires_actor(self):
        from django.core.exceptions import ValidationError
        from maintenance.services import change_task_status

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=7,
            title="فعالیت بدون کاربر",
        )

        with self.assertRaises(ValidationError):
            change_task_status(
                task_id=task.id,
                new_status=WorkOrderTask.Status.IN_PROGRESS,
                actor=None,
            )       

    
    def test_task_cannot_change_to_same_status(self):
        from django.core.exceptions import ValidationError
        from maintenance.services import change_task_status

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=9,
            title="فعالیت تکراری",
        )

        change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.IN_PROGRESS,
            actor=self.user,
        )

        with self.assertRaises(ValidationError):
            change_task_status(
                task_id=task.id,
                new_status=WorkOrderTask.Status.IN_PROGRESS,
                actor=self.user,
            )

    
    def test_invalid_task_status_transitions_are_rejected(self):
        from maintenance.services import change_task_status

        def create_task():
            last_task = (
                WorkOrderTask.objects
                .filter(work_order=self.work_order)
                .order_by("-sequence")
                .first()
            )

            next_sequence = (
                last_task.sequence + 1
                if last_task
                else 1
            )

            return WorkOrderTask.objects.create(
                work_order=self.work_order,
                sequence=next_sequence,
                title=f"Invalid Transition Test {next_sequence}",
            )

        task = create_task()
        change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.IN_PROGRESS,
            actor=self.user,
        )
        original_status = task.status
        def assert_invalid_transition(task, target_status):
            task.refresh_from_db()

            original_status = task.status

            with self.assertRaises(ValidationError):
                change_task_status(
                    task_id=task.id,
                    new_status=target_status,
                    actor=self.user,
                )

            task.refresh_from_db()

            self.assertEqual(
                task.status,
                original_status,
            )

        # 1. NOT_STARTED
        task = create_task()

        assert_invalid_transition(
            task,
            WorkOrderTask.Status.PAUSED,
        )
        assert_invalid_transition(
            task,
            WorkOrderTask.Status.COMPLETED,
        )

        # 2. IN_PROGRESS
        task = create_task()

        change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.IN_PROGRESS,
            actor=self.user,
        )

        assert_invalid_transition(
            task,
            WorkOrderTask.Status.NOT_STARTED,
        )

        # 3. PAUSED
        task = create_task()

        change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.IN_PROGRESS,
            actor=self.user,
        )

        change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.PAUSED,
            actor=self.user,
            pause_reason_code="WAITING_FOR_SPARE_PART",
        )

        assert_invalid_transition(
            task,
            WorkOrderTask.Status.NOT_STARTED,
        )
        assert_invalid_transition(
            task,
            WorkOrderTask.Status.COMPLETED,
        )

        # 4. COMPLETED
        task = create_task()

        change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.IN_PROGRESS,
            actor=self.user,
        )

        change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.COMPLETED,
            actor=self.user,
        )

        for target_status in [
            WorkOrderTask.Status.NOT_STARTED,
            WorkOrderTask.Status.IN_PROGRESS,
            WorkOrderTask.Status.PAUSED,
            WorkOrderTask.Status.SKIPPED,
        ]:
            assert_invalid_transition(task, target_status)

        # 5. SKIPPED
        task = create_task()

        change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.SKIPPED,
            actor=self.user,
        )

        for target_status in [
            WorkOrderTask.Status.NOT_STARTED,
            WorkOrderTask.Status.IN_PROGRESS,
            WorkOrderTask.Status.PAUSED,
            WorkOrderTask.Status.COMPLETED,
        ]:
            assert_invalid_transition(task, target_status)

    
    def test_skipped_task_records_actor_and_time(self):
        from maintenance.services import change_task_status

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=6,
            title="فعالیت رد شده",
        )

        result = change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.SKIPPED,
            actor=self.user,
            completion_note="این فعالیت دیگر موردنیاز نیست.",
        )

        result.refresh_from_db()

        self.assertEqual(
            result.status,
            WorkOrderTask.Status.SKIPPED,
        )
        self.assertIsNone(result.completed_by)
        self.assertIsNone(result.completed_at)
        self.assertEqual(
            result.completion_note,
            "این فعالیت دیگر موردنیاز نیست.",
        )
      

    def test_task_can_be_assigned_to_technician(self):
        from maintenance.services import assign_task

        technician_group = Group.objects.get(
            name="Maintenance Technician"
        )
        self.user.groups.add(technician_group)

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=11,
            title="تعمیر پمپ",
        )

        result = assign_task(
            task_id=task.id,
            technician=self.user,
            actor=self.user,
        )

        result.refresh_from_db()

        self.assertEqual(result.assigned_to, self.user)
        self.assertEqual(
            result.status,
            WorkOrderTask.Status.NOT_STARTED,
        )
    def test_task_cannot_be_assigned_to_inactive_technician(self):
        from django.core.exceptions import ValidationError
        from maintenance.services import assign_task

        inactive_user = User.objects.create_user(
            username="mt_inactive_user",
            password="test-password-123",
            is_active=False,
        )

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=12,
            title="فعالیت با تکنسین غیرفعال",
        )

        with self.assertRaises(ValidationError):
            assign_task(
                task_id=task.id,
                technician=inactive_user,
                actor=self.user,
            )    

    def test_started_task_cannot_be_reassigned(self):
        from django.core.exceptions import ValidationError
        from maintenance.services import assign_task, change_task_status

        another_user = User.objects.create_user(
            username="mt_another_user",
            password="test-password-123",
        )

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=13,
            title="فعالیت شروع‌شده",
        )

        change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.IN_PROGRESS,
            actor=self.user,
        )

        with self.assertRaises(ValidationError):
            assign_task(
                task_id=task.id,
                technician=another_user,
                actor=self.user,
            )    

    
    def test_user_without_permission_cannot_assign_task(self):
        from maintenance.services import assign_task

        unauthorized_user = User.objects.create_user(
            username="mt_unauthorized",
            password="test-password-123",
        )

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=14,
            title="فعالیت با کاربر بدون مجوز",
        )

        with self.assertRaises(ValidationError):
            assign_task(
                task_id=task.id,
                technician=self.user,
                actor=unauthorized_user,
            )

    def test_user_without_permission_cannot_start_task(self):
        from maintenance.services import change_task_status

        unauthorized_user = User.objects.create_user(
            username="mt_no_start_permission",
            password="test-password-123",
        )

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=15,
            title="فعالیت بدون مجوز شروع",
        )

        with self.assertRaises(ValidationError):
            change_task_status(
                task_id=task.id,
                new_status=WorkOrderTask.Status.IN_PROGRESS,
                actor=unauthorized_user,
            )

        
    def test_technician_cannot_start_task_assigned_to_another_user(self):
        from django.contrib.auth.models import Permission
        from maintenance.services import change_task_status

        another_user = User.objects.create_user(
            username="mt_assigned_user",
            password="test-password-123",
        )

        technician = User.objects.create_user(
            username="mt_limited_technician",
            password="test-password-123",
        )

        start_permission = Permission.objects.get(
            content_type__app_label="maintenance",
            codename="start_workordertask",
        )

        technician.user_permissions.add(start_permission)

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=16,
            title="فعالیت تخصیص‌یافته به تکنسین دیگر",
            assigned_to=another_user,
        )

        with self.assertRaises(ValidationError):
            change_task_status(
                task_id=task.id,
                new_status=WorkOrderTask.Status.IN_PROGRESS,
                actor=technician,
            )


    def test_inactive_user_cannot_change_task_status(self):
        from maintenance.services import change_task_status

        inactive_user = User.objects.create_user(
            username="mt_inactive_actor",
            password="test-password-123",
            is_active=False,
        )

        inactive_user.user_permissions.add(
            *self.user.user_permissions.all()
        )

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=17,
            title="فعالیت با کاربر غیرفعال",
        )

        with self.assertRaises(ValidationError):
            change_task_status(
                task_id=task.id,
                new_status=WorkOrderTask.Status.IN_PROGRESS,
                actor=inactive_user,
            )
    def test_task_status_change_creates_history(self):
        from maintenance.models import WorkOrderTaskStatusHistory
        from maintenance.services import change_task_status

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=18,
            title="تست ثبت تاریخچه وضعیت",
        )

        change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.IN_PROGRESS,
            actor=self.user,
        )

        history = WorkOrderTaskStatusHistory.objects.get(
            task=task,
        )

        self.assertEqual(
            history.from_status,
            WorkOrderTask.Status.NOT_STARTED,
        )

        self.assertEqual(
            history.to_status,
            WorkOrderTask.Status.IN_PROGRESS,
        )

        self.assertEqual(history.changed_by, self.user)  

    def test_user_with_permission_but_without_site_access_cannot_start_task(self):
        from maintenance.services import change_task_status

        unauthorized_site_user = User.objects.create_user(
            username="mt_no_site_access",
            password="test-password-123",
        )

        start_permission = Permission.objects.get(
            content_type__app_label="maintenance",
            codename="start_workordertask",
        )

        unauthorized_site_user.user_permissions.add(
            start_permission
        )

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=20,
            title="تست محدودیت دسترسی سایت",
        )

        with self.assertRaises(ValidationError):
            change_task_status(
                task_id=task.id,
                new_status=WorkOrderTask.Status.IN_PROGRESS,
                actor=unauthorized_site_user,
            )      

    def test_task_cannot_be_assigned_to_technician_without_site_access(self):
        from maintenance.services import assign_task

        technician = User.objects.create_user(
            username="mt_technician_no_site",
            password="test-password-123",
        )

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=21,
            title="تست تخصیص به تکنسین بدون دسترسی سایت",
        )

        with self.assertRaises(ValidationError):
            assign_task(
                task_id=task.id,
                technician=technician,
                actor=self.user,
            )        

    def test_task_cannot_be_assigned_to_user_outside_technician_group(self):
        technician = User.objects.create_user(
            username="not_a_technician",
            password="test123",
        )

        UserSiteAccess.objects.create(
            user=technician,
            site=self.site,
            is_active=True,
        )

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            title="Test assignment task",
        )

        with self.assertRaises(ValidationError):
            assign_task(
                task_id=task.id,
                technician=technician,
                actor=self.user,
            )   

    def test_create_work_order_task(self):
        self.user.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="maintenance",
                codename="add_workordertask",
            )
        )

        task = create_work_order_task(
            work_order_id=self.work_order.id,
            title="بازرسی اولیه پمپ",
            description="بررسی وضعیت ظاهری و نشتی پمپ",
            actor=self.user,
        )

        self.assertEqual(task.work_order, self.work_order)
        self.assertEqual(task.title, "بازرسی اولیه پمپ")
        self.assertEqual(task.sequence, 1)
        self.assertEqual(
            task.status,
            WorkOrderTask.Status.NOT_STARTED,
        )      

    def test_create_work_order_task_creates_initial_history(self):
        from maintenance.models import WorkOrderTaskStatusHistory

        self.user.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="maintenance",
                codename="add_workordertask",
            )
        )

        task = create_work_order_task(
            work_order_id=self.work_order.id,
            title="بررسی یاتاقان پمپ",
            actor=self.user,
        )

        history = WorkOrderTaskStatusHistory.objects.get(
            task=task,
        )

        self.assertEqual(history.from_status, "")
        self.assertEqual(
            history.to_status,
            WorkOrderTask.Status.NOT_STARTED,
        )
        self.assertEqual(history.changed_by, self.user)
        self.assertEqual(history.comment, "ایجاد اولیه فعالیت")          

    def test_user_without_site_access_cannot_create_task(self):
        unauthorized_user = User.objects.create_user(
            username="unauthorized_creator",
            password="test123",
        )

        permission = Permission.objects.get(
            content_type__app_label="maintenance",
            codename="add_workordertask",
        )

        unauthorized_user.user_permissions.add(permission)

        with self.assertRaises(ValidationError):
            create_work_order_task(
                work_order_id=self.work_order.id,
                title="فعالیت غیرمجاز",
                actor=unauthorized_user,
            )    

    def test_user_without_permission_cannot_create_task(self):
        unauthorized_user = User.objects.create_user(
            username="no_permission_creator",
            password="test123",
        )

        UserSiteAccess.objects.create(
            user=unauthorized_user,
            site=self.site,
            is_active=True,
        )

        with self.assertRaises(ValidationError):
            create_work_order_task(
                work_order_id=self.work_order.id,
                title="فعالیت بدون مجوز",
                actor=unauthorized_user,
            )        

    def test_create_work_order_task_increments_sequence(self):
        self.user.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="maintenance",
                codename="add_workordertask",
            )
        )

        first_task = create_work_order_task(
            work_order_id=self.work_order.id,
            title="فعالیت اول",
            actor=self.user,
        )

        second_task = create_work_order_task(
            work_order_id=self.work_order.id,
            title="فعالیت دوم",
            actor=self.user,
        )

        self.assertEqual(first_task.sequence, 1)
        self.assertEqual(second_task.sequence, 2)        

    def test_create_work_order_task_rejects_duplicate_sequence(self):
        self.user.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="maintenance",
                codename="add_workordertask",
            )
        )

        create_work_order_task(
            work_order_id=self.work_order.id,
            title="فعالیت اول",
            sequence=5,
            actor=self.user,
        )

        with self.assertRaises(ValidationError):
            create_work_order_task(
                work_order_id=self.work_order.id,
                title="فعالیت تکراری",
                sequence=5,
                actor=self.user,
            )    

    def test_create_work_order_task_rejects_empty_title(self):
        self.user.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="maintenance",
                codename="add_workordertask",
            )
        )

        with self.assertRaises(ValidationError):
            create_work_order_task(
                work_order_id=self.work_order.id,
                title="   ",
                actor=self.user,
            )    

    def test_create_work_order_task_rejects_negative_duration(self):
        self.user.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="maintenance",
                codename="add_workordertask",
            )
        )

        with self.assertRaises(ValidationError):
            create_work_order_task(
                work_order_id=self.work_order.id,
                title="بررسی پمپ",
                planned_duration_minutes=-30,
                actor=self.user,
            )      

    
    def test_task_rejects_end_time_before_start_time(self):
        from django.core.exceptions import ValidationError
        from datetime import timedelta
        from django.utils import timezone

        now = timezone.now()

        task = WorkOrderTask(
            work_order=self.work_order,
            sequence=7,
            title="تست اعتبارسنجی زمان",
            actual_start=now,
            actual_end=now - timedelta(minutes=10),
        )

        with self.assertRaises(ValidationError):
            task.full_clean()
              
    
    def test_completed_task_requires_actual_start(self):
        from django.core.exceptions import ValidationError
        from django.utils import timezone

        task = WorkOrderTask(
            work_order=self.work_order,
            sequence=8,
            title="تست تکمیل بدون شروع",
            status=WorkOrderTask.Status.COMPLETED,
            actual_end=timezone.now(),
            completed_by=self.user,
            completed_at=timezone.now(),
        )

        with self.assertRaises(ValidationError) as context:
            task.full_clean()

        self.assertIn("actual_start", context.exception.message_dict)

   
    def test_skipped_task_rejects_completion_fields(self):
        from django.core.exceptions import ValidationError
        from django.utils import timezone

        task = WorkOrderTask(
            work_order=self.work_order,
            sequence=9,
            title="تست اعتبارسنجی فعالیت ردشده",
            status=WorkOrderTask.Status.SKIPPED,
            completed_by=self.user,
            completed_at=timezone.now(),
        )

        with self.assertRaises(ValidationError) as context:
            task.full_clean()

        self.assertIn("completed_by", context.exception.message_dict)
        self.assertIn("completed_at", context.exception.message_dict)
     
    
    def test_completed_task_requires_actual_end(self):
        from django.core.exceptions import ValidationError
        from django.utils import timezone

        task = WorkOrderTask(
            work_order=self.work_order,
            sequence=10,
            title="تست تکمیل بدون زمان پایان",
            status=WorkOrderTask.Status.COMPLETED,
            actual_start=timezone.now(),
            completed_by=self.user,
            completed_at=timezone.now(),
        )

        with self.assertRaises(ValidationError) as context:
            task.full_clean()

        self.assertIn("actual_end", context.exception.message_dict)

    
    def test_skipped_started_task_records_actual_end(self):
        from maintenance.services import change_task_status

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=11,
            title="تست ثبت زمان توقف",
        )

        change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.IN_PROGRESS,
            actor=self.user,
        )

        result = change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.SKIPPED,
            actor=self.user,
            completion_note="ادامه فعالیت ضروری نیست.",
        )

        result.refresh_from_db()

        self.assertEqual(
            result.status,
            WorkOrderTask.Status.SKIPPED,
        )
        self.assertIsNotNone(result.actual_start)
        self.assertIsNotNone(result.actual_end)
        self.assertIsNone(result.completed_by)
        self.assertIsNone(result.completed_at)

    
    def test_skipped_not_started_task_has_no_actual_times(self):
        from maintenance.services import change_task_status

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=12,
            title="تست رد شدن بدون شروع",
        )

        result = change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.SKIPPED,
            actor=self.user,
            completion_note="این فعالیت از ابتدا موردنیاز نبود.",
        )

        result.refresh_from_db()

        self.assertEqual(
            result.status,
            WorkOrderTask.Status.SKIPPED,
        )
        self.assertIsNone(result.actual_start)
        self.assertIsNone(result.actual_end)
        self.assertIsNone(result.completed_by)
        self.assertIsNone(result.completed_at)

    def test_task_time_segment_can_be_created(self):
        from django.utils import timezone
        from maintenance.models import WorkOrderTaskTimeSegment

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=13,
            title="تست بازه کاری",
        )

        started_at = timezone.now()

        segment = WorkOrderTaskTimeSegment.objects.create(
            task=task,
            segment_type=WorkOrderTaskTimeSegment.SegmentType.WORK,
            started_at=started_at,
            started_by=self.user,
        )

        self.assertEqual(segment.task, task)
        self.assertEqual(
            segment.segment_type,
            WorkOrderTaskTimeSegment.SegmentType.WORK,
        )
        self.assertEqual(segment.started_by, self.user)
        self.assertIsNone(segment.ended_at)   

    def test_pause_time_segment_requires_reason_code(self):
        from django.core.exceptions import ValidationError
        from django.utils import timezone
        from maintenance.models import WorkOrderTaskTimeSegment

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=14,
            title="تست توقف فعالیت",
        )

        segment = WorkOrderTaskTimeSegment(
            task=task,
            segment_type=WorkOrderTaskTimeSegment.SegmentType.PAUSE,
            started_at=timezone.now(),
            started_by=self.user,
            reason_code="",
        )

        with self.assertRaises(ValidationError):
            segment.full_clean()    
    
    def test_time_segment_rejects_end_before_start(self):
        from datetime import timedelta
        from django.core.exceptions import ValidationError
        from django.utils import timezone
        from maintenance.models import WorkOrderTaskTimeSegment

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=15,
            title="تست ترتیب زمانی بازه",
        )

        now = timezone.now()

        segment = WorkOrderTaskTimeSegment(
            task=task,
            segment_type=WorkOrderTaskTimeSegment.SegmentType.WORK,
            started_at=now,
            ended_at=now - timedelta(minutes=10),
            started_by=self.user,
            ended_by=self.user,
        )

        with self.assertRaises(ValidationError):
            segment.full_clean()

    def test_open_pause_time_segment_can_be_created(self):
        from django.utils import timezone
        from maintenance.models import WorkOrderTaskTimeSegment

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=16,
            title="تست بازه توقف باز",
        )

        segment = WorkOrderTaskTimeSegment.objects.create(
            task=task,
            segment_type=WorkOrderTaskTimeSegment.SegmentType.PAUSE,
            started_at=timezone.now(),
            started_by=self.user,
            reason_code="WAITING_FOR_SPARE_PART",
        )

        self.assertIsNone(segment.ended_at)
        self.assertEqual(
            segment.reason_code,
            "WAITING_FOR_SPARE_PART",
        )        

    def test_time_segment_can_be_closed(self):
        from django.utils import timezone
        from maintenance.models import WorkOrderTaskTimeSegment

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=17,
            title="تست پایان بازه کاری",
        )

        segment = WorkOrderTaskTimeSegment.objects.create(
            task=task,
            segment_type=WorkOrderTaskTimeSegment.SegmentType.WORK,
            started_at=timezone.now(),
            started_by=self.user,
        )

        segment.ended_at = timezone.now()
        segment.ended_by = self.user
        segment.full_clean()
        segment.save()

        segment.refresh_from_db()

        self.assertIsNotNone(segment.ended_at)
        self.assertEqual(segment.ended_by, self.user)    
    

    def test_task_cannot_have_two_open_time_segments(self):
        from django.db import IntegrityError, transaction
        from django.utils import timezone
        from maintenance.models import WorkOrderTaskTimeSegment

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=18,
            title="تست محدودیت بازه باز",
        )

        WorkOrderTaskTimeSegment.objects.create(
            task=task,
            segment_type=WorkOrderTaskTimeSegment.SegmentType.WORK,
            started_at=timezone.now(),
            started_by=self.user,
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                WorkOrderTaskTimeSegment.objects.create(
                    task=task,
                    segment_type=WorkOrderTaskTimeSegment.SegmentType.PAUSE,
                    started_at=timezone.now(),
                    started_by=self.user,
                    reason_code="WAITING_FOR_SPARE_PART",
                )
      
       
    def test_open_time_segments_are_included_in_duration_calculations(self):
        from datetime import timedelta
        from unittest.mock import patch
        from django.utils import timezone
        from maintenance.models import WorkOrderTaskTimeSegment

        now = timezone.now()
        start = now - timedelta(hours=2)

        work_task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=100,
            title="تست محاسبه زمان کار باز",
        )

        pause_task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=101,
            title="تست محاسبه زمان توقف باز",
        )

        WorkOrderTaskTimeSegment.objects.create(
            task=work_task,
            segment_type=WorkOrderTaskTimeSegment.SegmentType.WORK,
            started_at=start,
            started_by=self.user,
        )

        WorkOrderTaskTimeSegment.objects.create(
            task=pause_task,
            segment_type=WorkOrderTaskTimeSegment.SegmentType.PAUSE,
            started_at=start,
            started_by=self.user,
            reason_code="WAITING_FOR_SPARE_PART",
        )

        with patch("django.utils.timezone.now", return_value=now):
            self.assertEqual(
                work_task.total_work_duration_seconds,
                7200,
            )
            self.assertEqual(
                work_task.total_elapsed_duration_seconds,
                7200,
            )
            self.assertEqual(
                pause_task.total_pause_duration_seconds,
                7200,
            )
            self.assertEqual(
                pause_task.total_elapsed_duration_seconds,
                7200,
            )
 
    def test_task_calculates_work_and_pause_durations(self):
        from datetime import timedelta
        from django.utils import timezone
        from maintenance.models import WorkOrderTaskTimeSegment

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=19,
            title="تست محاسبه زمان کار و توقف",
        )

        now = timezone.now()

        # دو ساعت کار
        WorkOrderTaskTimeSegment.objects.create(
            task=task,
            segment_type=WorkOrderTaskTimeSegment.SegmentType.WORK,
            started_at=now - timedelta(hours=5),
            ended_at=now - timedelta(hours=3),
            started_by=self.user,
            ended_by=self.user,
        )

        # یک ساعت توقف
        WorkOrderTaskTimeSegment.objects.create(
            task=task,
            segment_type=WorkOrderTaskTimeSegment.SegmentType.PAUSE,
            started_at=now - timedelta(hours=3),
            ended_at=now - timedelta(hours=2),
            started_by=self.user,
            ended_by=self.user,
            reason_code="WAITING_FOR_SPARE_PART",
        )

        # یک ساعت کار
        WorkOrderTaskTimeSegment.objects.create(
            task=task,
            segment_type=WorkOrderTaskTimeSegment.SegmentType.WORK,
            started_at=now - timedelta(hours=2),
            ended_at=now - timedelta(hours=1),
            started_by=self.user,
            ended_by=self.user,
        )

        self.assertEqual(
            task.total_work_duration_seconds,
            3 * 60 * 60,
        )

        self.assertEqual(
            task.total_pause_duration_seconds,
            60 * 60,
        )  

    def test_task_calculates_total_elapsed_duration(self):
        from datetime import timedelta
        from django.utils import timezone
        from maintenance.models import WorkOrderTaskTimeSegment

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=20,
            title="تست زمان سپری‌شده",
        )

        now = timezone.now()

        WorkOrderTaskTimeSegment.objects.create(
            task=task,
            segment_type=WorkOrderTaskTimeSegment.SegmentType.WORK,
            started_at=now - timedelta(hours=5),
            ended_at=now - timedelta(hours=3),
            started_by=self.user,
            ended_by=self.user,
        )

        WorkOrderTaskTimeSegment.objects.create(
            task=task,
            segment_type=WorkOrderTaskTimeSegment.SegmentType.PAUSE,
            started_at=now - timedelta(hours=3),
            ended_at=now - timedelta(hours=2),
            started_by=self.user,
            ended_by=self.user,
            reason_code="WAITING_FOR_SPARE_PART",
        )

        WorkOrderTaskTimeSegment.objects.create(
            task=task,
            segment_type=WorkOrderTaskTimeSegment.SegmentType.WORK,
            started_at=now - timedelta(hours=2),
            ended_at=now - timedelta(hours=1),
            started_by=self.user,
            ended_by=self.user,
        )

        self.assertEqual(
            task.total_elapsed_duration_seconds,
            4 * 60 * 60,
        )    

    def test_work_segment_rejects_pause_reason(self):
        from django.core.exceptions import ValidationError
        from django.utils import timezone
        from maintenance.models import WorkOrderTaskTimeSegment

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=21,
            title="تست علت توقف در بازه کاری",
        )

        segment = WorkOrderTaskTimeSegment(
            task=task,
            segment_type=WorkOrderTaskTimeSegment.SegmentType.WORK,
            started_at=timezone.now(),
            started_by=self.user,
            reason_code="WAITING_FOR_SPARE_PART",
        )

        with self.assertRaises(ValidationError):
            segment.full_clean()    

    def test_pause_segment_rejects_invalid_reason_code(self):
        from django.core.exceptions import ValidationError
        from django.utils import timezone
        from maintenance.models import WorkOrderTaskTimeSegment

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=22,
            title="تست علت توقف نامعتبر",
        )

        segment = WorkOrderTaskTimeSegment(
            task=task,
            segment_type=WorkOrderTaskTimeSegment.SegmentType.PAUSE,
            started_at=timezone.now(),
            started_by=self.user,
            reason_code="INVALID_REASON",
        )

        with self.assertRaises(ValidationError):
            segment.full_clean()        

    def test_task_pause_resume_lifecycle(self):
        from maintenance.services import (
            create_work_order_task,
            change_task_status,
        )
        self.user.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="maintenance",
                codename="add_workordertask",
            )
        )
        task = create_work_order_task(
            work_order_id=self.work_order.id,
            title="Pause Resume Lifecycle Test",
            actor=self.user,
            sequence=23,
        )

        # شروع کار
        change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.IN_PROGRESS,
            actor=self.user,
        )

        # توقف اول
        change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.PAUSED,
            actor=self.user,
            pause_reason_code="WAITING_FOR_SPARE_PART",
        )

        # ادامه کار
        change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.IN_PROGRESS,
            actor=self.user,
        )

        # توقف دوم
        change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.PAUSED,
            actor=self.user,
            pause_reason_code="WAITING_FOR_PERMIT",
        )

        # ادامه مجدد
        change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.IN_PROGRESS,
            actor=self.user,
        )

        # تکمیل کار
        change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.COMPLETED,
            actor=self.user,
        )

        task.refresh_from_db()

        self.assertEqual(task.status, WorkOrderTask.Status.COMPLETED)

        segments = list(
            task.time_segments.order_by("started_at")
        )

        self.assertEqual(len(segments), 5)

        self.assertEqual(
            [segment.segment_type for segment in segments],
            ["WORK", "PAUSE", "WORK", "PAUSE", "WORK"],
        )

        self.assertEqual(
            segments[1].reason_code,
            "WAITING_FOR_SPARE_PART",
        )

        self.assertEqual(
            segments[3].reason_code,
            "WAITING_FOR_PERMIT",
        )

        for segment in segments:
            self.assertIsNotNone(segment.ended_at)
            self.assertIsNotNone(segment.ended_by)   

        
    def test_task_status_history_and_time_segments_remain_consistent(self):
        from maintenance.services import (
            create_work_order_task,
            change_task_status,
        )
        from maintenance.models import (
            WorkOrderTaskStatusHistory,
            WorkOrderTaskTimeSegment,
        )

        self.user.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="maintenance",
                codename="add_workordertask",
            )
        )

        task = create_work_order_task(
            work_order_id=self.work_order.id,
            title="Status Consistency Test",
            actor=self.user,
            sequence=25,
        )

        def assert_consistency(expected_status, expected_open_segment_type):
            task.refresh_from_db()

            # 1. بررسی وضعیت فعلی Task
            self.assertEqual(task.status, expected_status)

            # 2. بررسی آخرین رکورد تاریخچه
            latest_history = (
                WorkOrderTaskStatusHistory.objects
                .filter(task=task)
                .order_by("-created_at")
                .first()
            )

            self.assertIsNotNone(latest_history)
            self.assertEqual(
                latest_history.to_status,
                expected_status,
            )

            # 3. بررسی بازه زمانی باز
            open_segments = list(
                task.time_segments.filter(ended_at__isnull=True)
            )

            if expected_open_segment_type is None:
                self.assertEqual(len(open_segments), 0)
            else:
                self.assertEqual(len(open_segments), 1)
                self.assertEqual(
                    open_segments[0].segment_type,
                    expected_open_segment_type,
                )

        # وضعیت اولیه
        assert_consistency(
            WorkOrderTask.Status.NOT_STARTED,
            None,
        )

        # شروع فعالیت
        change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.IN_PROGRESS,
            actor=self.user,
        )
        assert_consistency(
            WorkOrderTask.Status.IN_PROGRESS,
            WorkOrderTaskTimeSegment.SegmentType.WORK,
        )

        # توقف فعالیت
        change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.PAUSED,
            actor=self.user,
            pause_reason_code="WAITING_FOR_SPARE_PART",
        )
        assert_consistency(
            WorkOrderTask.Status.PAUSED,
            WorkOrderTaskTimeSegment.SegmentType.PAUSE,
        )

        # ادامه فعالیت
        change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.IN_PROGRESS,
            actor=self.user,
        )
        assert_consistency(
            WorkOrderTask.Status.IN_PROGRESS,
            WorkOrderTaskTimeSegment.SegmentType.WORK,
        )

        # تکمیل فعالیت
        change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.COMPLETED,
            actor=self.user,
        )
        assert_consistency(
            WorkOrderTask.Status.COMPLETED,
            None,
        )

        # کنترل نهایی: تمام بازه‌ها بسته باشند
        self.assertFalse(
            task.time_segments.filter(ended_at__isnull=True).exists()
        )

    
    def test_task_pause_resume_calculates_exact_durations(self):
        from datetime import timedelta
        from django.utils import timezone
        from maintenance.services import (
            create_work_order_task,
            change_task_status,
        )

        self.user.user_permissions.add(
            Permission.objects.get(
                content_type__app_label="maintenance",
                codename="add_workordertask",
            )
        )

        task = create_work_order_task(
            work_order_id=self.work_order.id,
            title="Exact Duration Test",
            actor=self.user,
            sequence=24,
        )

        # اجرای چرخه واقعی وضعیت فعالیت
        change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.IN_PROGRESS,
            actor=self.user,
        )

        change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.PAUSED,
            actor=self.user,
            pause_reason_code="WAITING_FOR_SPARE_PART",
        )

        change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.IN_PROGRESS,
            actor=self.user,
        )

        change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.PAUSED,
            actor=self.user,
            pause_reason_code="WAITING_FOR_PERMIT",
        )

        change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.IN_PROGRESS,
            actor=self.user,
        )

        change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.COMPLETED,
            actor=self.user,
        )

        # تعیین زمان‌های دقیق برای شش نقطه زمانی چرخه
        start = timezone.now().replace(microsecond=0)

        timeline = [
            start,
            start + timedelta(hours=2),
            start + timedelta(hours=3),
            start + timedelta(hours=4),
            start + timedelta(hours=6),
            start + timedelta(hours=9),
        ]

        segments = list(
            task.time_segments.order_by("started_at")
        )

        self.assertEqual(len(segments), 5)

        for index, segment in enumerate(segments):
            segment.started_at = timeline[index]
            segment.ended_at = timeline[index + 1]
            segment.save(
                update_fields=["started_at", "ended_at"]
            )

        task.refresh_from_db()

        self.assertEqual(
            task.total_work_duration_seconds,
            6 * 60 * 60,
        )

        self.assertEqual(
            task.total_pause_duration_seconds,
            3 * 60 * 60,
        )

        self.assertEqual(
            task.total_elapsed_duration_seconds,
            9 * 60 * 60,
        )



class TaskPerformanceReportViewTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.organization = Organization.objects.create(
            code="REPORT-TEST-ORG",
            name="Report Test Organization",
        )

        cls.site = Site.objects.create(
            organization=cls.organization,
            code="REPORT-TEST-SITE",
            name="Report Test Site",
            is_active=True,
        )

        cls.user = User.objects.create_user(
            username="report_test_user",
            password="test-password-123",
        )

        UserSiteAccess.objects.create(
            user=cls.user,
            site=cls.site,
            is_active=True,
        )

        cls.report_permission = Permission.objects.get(
            content_type__app_label="maintenance",
            codename="view_task_performance_report",
        )

        cls.user.user_permissions.add(cls.report_permission)

        cls.work_order = WorkOrder.objects.create(
            site=cls.site,
            equipment=cls.equipment,
            title="Report Test Work Order",
            created_by=cls.user,
        )

    @classmethod
    def setUpTestData(cls):
        cls.organization = Organization.objects.create(
            code="REPORT-TEST-ORG",
            name="Report Test Organization",
        )

        cls.site = Site.objects.create(
            organization=cls.organization,
            code="REPORT-TEST-SITE",
            name="Report Test Site",
            is_active=True,
        )

        cls.equipment_class = EquipmentClass.objects.create(
            code="REPORT-TEST-PUMP",
            name="Report Test Pump Class",
        )

        cls.equipment_type = EquipmentType.objects.create(
            equipment_class=cls.equipment_class,
            code="REPORT-TEST-CENTRIFUGAL",
            name="Report Test Centrifugal Pump",
        )

        cls.functional_location = FunctionalLocation.objects.create(
            site=cls.site,
            code="REPORT-TEST-FLOC",
            name="Report Test Location",
        )

        cls.equipment = Equipment.objects.create(
            site=cls.site,
            functional_location=cls.functional_location,
            equipment_type=cls.equipment_type,
            tag_number="REPORT-P-101",
            name="Report Test Pump",
        )

        cls.user = User.objects.create_user(
            username="report_test_user",
            password="test-password-123",
        )

        UserSiteAccess.objects.create(
            user=cls.user,
            site=cls.site,
            is_active=True,
        )

        cls.report_permission = Permission.objects.get(
            content_type__app_label="maintenance",
            codename="view_task_performance_report",
        )

        cls.user.user_permissions.add(cls.report_permission)

        cls.work_order = WorkOrder.objects.create(
            site=cls.site,
            equipment=cls.equipment,
            title="Report Test Work Order",
            created_by=cls.user,
        )

    def create_task(
        self,
        title="Report Test Task",
        planned_duration_minutes=180,
        actual_start=None,
    ):
        last_task = (
            WorkOrderTask.objects
            .filter(work_order=self.work_order)
            .order_by("-sequence")
            .first()
        )

        sequence = (
            last_task.sequence + 1
            if last_task is not None
            else 1
        )

        return WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=sequence,
            title=title,
            planned_duration_minutes=planned_duration_minutes,
            actual_start=actual_start,
        )

    def login_user(self):
        self.client.login(
            username="report_test_user",
            password="test-password-123",
        )

    def test_unauthenticated_user_is_redirected_to_login(self):
        response = self.client.get(
            "/maintenance/reports/task-performance/"
        )

        self.assertEqual(response.status_code, 302)

    def test_user_without_report_permission_gets_403(self):
        self.user.user_permissions.remove(self.report_permission)

        self.login_user()

        response = self.client.get(
            "/maintenance/reports/task-performance/"
        )

        self.assertEqual(response.status_code, 403)

    def test_user_with_permission_can_open_report(self):
        self.login_user()

        response = self.client.get(
            "/maintenance/reports/task-performance/"
        )

        self.assertEqual(response.status_code, 200)

        self.assertTemplateUsed(
            response,
            "maintenance/task_performance_report.html",
        )

    def test_report_contains_available_site_for_user(self):
        self.login_user()

        response = self.client.get(
            "/maintenance/reports/task-performance/"
        )

        self.assertContains(
            response,
            self.site.name,
        )

        self.assertContains(
            response,
            self.site.code,
        )

    def test_report_shows_task_data(self):
        task = self.create_task(
            title="تست گزارش عملکرد",
            planned_duration_minutes=120,
        )

        self.login_user()

        response = self.client.get(
            "/maintenance/reports/task-performance/"
        )

        self.assertEqual(response.status_code, 200)

        self.assertContains(
            response,
            task.title,
        )

        self.assertContains(
            response,
            self.work_order.title,
        )

    def test_report_calculates_work_pause_and_variance(self):
        from datetime import timedelta
        from django.utils import timezone
        from maintenance.models import WorkOrderTaskTimeSegment

        start = timezone.now() - timedelta(hours=5)

        task = self.create_task(
            title="تست محاسبه گزارش",
            planned_duration_minutes=180,
            actual_start=start,
        )

        WorkOrderTaskTimeSegment.objects.create(
            task=task,
            segment_type=WorkOrderTaskTimeSegment.SegmentType.WORK,
            started_at=start,
            ended_at=start + timedelta(hours=2),
            started_by=self.user,
            ended_by=self.user,
        )

        WorkOrderTaskTimeSegment.objects.create(
            task=task,
            segment_type=WorkOrderTaskTimeSegment.SegmentType.PAUSE,
            started_at=start + timedelta(hours=2),
            ended_at=start + timedelta(hours=2, minutes=30),
            started_by=self.user,
            ended_by=self.user,
            reason_code="WAITING_FOR_SPARE_PART",
        )

        WorkOrderTaskTimeSegment.objects.create(
            task=task,
            segment_type=WorkOrderTaskTimeSegment.SegmentType.WORK,
            started_at=start + timedelta(hours=2, minutes=30),
            ended_at=start + timedelta(hours=3, minutes=30),
            started_by=self.user,
            ended_by=self.user,
        )

        self.login_user()

        response = self.client.get(
            "/maintenance/reports/task-performance/"
        )

        self.assertEqual(response.status_code, 200)

        report_rows = response.context["report_rows"]

        self.assertEqual(len(report_rows), 1)

        row = report_rows[0]

        self.assertEqual(
            row["planned_minutes"],
            180,
        )

        self.assertEqual(
            row["actual_work_minutes"],
            180,
        )

        self.assertEqual(
            row["actual_pause_minutes"],
            30,
        )

        self.assertEqual(
            row["pause_count"],
            1,
        )

        self.assertEqual(
            row["variance_minutes"],
            0,
        )

        self.assertEqual(
            row["pause_details"][0]["reason_code"],
            "WAITING_FOR_SPARE_PART",
        )

        self.assertEqual(
            row["pause_details"][0]["duration_minutes"],
            30,
        )

    def test_report_site_filter_returns_tasks_of_selected_site(self):
        task = self.create_task(
            title="تست فیلتر سایت",
            planned_duration_minutes=60,
        )

        self.login_user()

        response = self.client.get(
            "/maintenance/reports/task-performance/",
            {
                "site": str(self.site.id),
            },
        )

        self.assertEqual(response.status_code, 200)

        report_rows = response.context["report_rows"]

        self.assertEqual(
            len(report_rows),
            1,
        )

        self.assertEqual(
            report_rows[0]["task"],
            task,
        )

        self.assertEqual(
            response.context["selected_site"],
            str(self.site.id),
        )

    def test_invalid_site_filter_is_ignored(self):
        task = self.create_task(
            title="تست سایت نامعتبر",
            planned_duration_minutes=60,
        )

        self.login_user()

        response = self.client.get(
            "/maintenance/reports/task-performance/",
            {
                "site": "00000000-0000-0000-0000-000000000000"
            },
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.context["selected_site"],
            "",
        )

        self.assertEqual(
            len(response.context["report_rows"]),
            1,
        )

        self.assertEqual(
            response.context["report_rows"][0]["task"],
            task,
        )

    def test_start_date_filter(self):
        from datetime import timedelta
        from django.utils import timezone

        today = timezone.localdate()

        task_today = self.create_task(
            title="Task Today",
            planned_duration_minutes=60,
            actual_start=timezone.now(),
        )

        task_old = self.create_task(
            title="Task Old",
            planned_duration_minutes=60,
            actual_start=timezone.now() - timedelta(days=10),
        )

        self.login_user()

        response = self.client.get(
            "/maintenance/reports/task-performance/",
            {
                "start_date": today.isoformat(),
            },
        )

        self.assertEqual(response.status_code, 200)

        tasks = [
            row["task"]
            for row in response.context["report_rows"]
        ]

        self.assertIn(task_today, tasks)
        self.assertNotIn(task_old, tasks)

    def test_end_date_filter(self):
        from datetime import timedelta
        from django.utils import timezone

        today = timezone.localdate()

        task_today = self.create_task(
            title="Task Today End Date",
            planned_duration_minutes=60,
            actual_start=timezone.now(),
        )

        task_future = self.create_task(
            title="Task Future End Date",
            planned_duration_minutes=60,
            actual_start=timezone.now() + timedelta(days=10),
        )

        self.login_user()

        response = self.client.get(
            "/maintenance/reports/task-performance/",
            {
                "end_date": today.isoformat(),
            },
        )

        self.assertEqual(response.status_code, 200)

        tasks = [
            row["task"]
            for row in response.context["report_rows"]
        ]

        self.assertIn(task_today, tasks)
        self.assertNotIn(task_future, tasks)

    def test_user_without_site_access_sees_no_tasks(self):
        unauthorized_user = User.objects.create_user(
            username="report_no_site_access",
            password="test-password-123",
        )

        unauthorized_user.user_permissions.add(
            self.report_permission
        )

        self.client.login(
            username="report_no_site_access",
            password="test-password-123",
        )

        response = self.client.get(
            "/maintenance/reports/task-performance/"
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            len(response.context["report_rows"]),
            0,
        )

    def test_inactive_site_is_not_available(self):
        self.site.is_active = False
        self.site.save(update_fields=["is_active"])

        self.login_user()

        response = self.client.get(
            "/maintenance/reports/task-performance/"
        )

        available_sites = list(
            response.context["available_sites"]
        )

        self.assertNotIn(
            self.site,
            available_sites,
        )

        self.assertEqual(
            len(response.context["report_rows"]),
            0,
        )

    def test_superuser_can_see_active_site(self):
        from django.contrib.auth import get_user_model

        UserModel = get_user_model()

        superuser = UserModel.objects.create_superuser(
            username="report_superuser",
            password="test-password-123",
        )

        self.client.login(
            username="report_superuser",
            password="test-password-123",
        )

        response = self.client.get(
            "/maintenance/reports/task-performance/"
        )

        self.assertEqual(response.status_code, 200)

        available_sites = list(
            response.context["available_sites"]
        )

        self.assertIn(
            self.site,
            available_sites,
        )       


class WorkOrderTaskViewTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        Group.objects.get_or_create(
            name="Maintenance Technician"
        )

        cls.organization = Organization.objects.create(
            code="UI-TEST-ORG",
            name="UI Test Organization",
        )

        cls.site = Site.objects.create(
            organization=cls.organization,
            code="UI-TEST-SITE",
            name="UI Test Site",
        )

        cls.equipment_class = EquipmentClass.objects.create(
            code="UI-TEST-PUMP",
            name="UI Test Pump",
        )

        cls.equipment_type = EquipmentType.objects.create(
            equipment_class=cls.equipment_class,
            code="UI-TEST-CENTRIFUGAL",
            name="UI Test Centrifugal Pump",
        )

        cls.functional_location = FunctionalLocation.objects.create(
            site=cls.site,
            code="UI-TEST-FL",
            name="UI Test Functional Location",
        )

        cls.equipment = Equipment.objects.create(
            site=cls.site,
            functional_location=cls.functional_location,
            equipment_type=cls.equipment_type,
            tag_number="UI-P-101",
            name="UI Test Pump",
        )

        cls.user = User.objects.create_user(
            username="ui_test_user",
            password="test-password-123",
        )

        UserSiteAccess.objects.create(
            user=cls.user,
            site=cls.site,
            is_active=True,
        )

        permissions = Permission.objects.filter(
            content_type__app_label="maintenance",
            codename__in=[
                "start_workordertask",
                "complete_workordertask",
                "pause_workordertask",
            ],
        )

        cls.user.user_permissions.add(*permissions)

        technician_group = Group.objects.get(
            name="Maintenance Technician"
        )
        cls.user.groups.add(technician_group)

        cls.work_order = WorkOrder.objects.create(
            site=cls.site,
            equipment=cls.equipment,
            title="UI Test Work Order",
            created_by=cls.user,
        )

    def setUp(self):
        self.client.force_login(self.user)

    def test_work_order_detail_page(self):
        response = self.client.get(
            reverse(
                "maintenance:work_order_detail",
                kwargs={"pk": self.work_order.pk},
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            self.work_order.work_order_number,
        )
        self.assertContains(
            response,
            "UI Test Work Order",
        )

    def test_task_detail_and_full_lifecycle(self):
        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="UI Lifecycle Test Task",
            planned_duration_minutes=30,
            assigned_to=self.user,
            status=WorkOrderTask.Status.NOT_STARTED,
        )

        response = self.client.get(
            reverse(
                "maintenance:task_detail",
                kwargs={"pk": task.pk},
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "UI Lifecycle Test Task",
        )
        self.assertContains(
            response,
            "شروع فعالیت",
        )

        response = self.client.post(
            reverse(
                "maintenance:task_start",
                kwargs={"pk": task.pk},
            )
        )

        self.assertRedirects(
            response,
            reverse(
                "maintenance:task_detail",
                kwargs={"pk": task.pk},
            ),
        )

        task.refresh_from_db()

        self.assertEqual(
            task.status,
            WorkOrderTask.Status.IN_PROGRESS,
        )

        self.assertIsNotNone(task.actual_start)

        from maintenance.models import WorkOrderTaskTimeSegment

        work_segment = (
            WorkOrderTaskTimeSegment.objects
            .filter(
                task=task,
                segment_type=WorkOrderTaskTimeSegment.SegmentType.WORK,
            )
            .first()
        )

        self.assertIsNotNone(work_segment)
        self.assertIsNone(work_segment.ended_at)

        response = self.client.post(
            reverse(
                "maintenance:task_pause",
                kwargs={"pk": task.pk},
            ),
            {
                "pause_reason_code": "WAITING_FOR_SPARE_PART",
            },
        )

        self.assertRedirects(
            response,
            reverse(
                "maintenance:task_detail",
                kwargs={"pk": task.pk},
            ),
        )

        task.refresh_from_db()

        self.assertEqual(
            task.status,
            WorkOrderTask.Status.PAUSED,
        )

        work_segment.refresh_from_db()

        self.assertIsNotNone(work_segment.ended_at)

        pause_segment = (
            WorkOrderTaskTimeSegment.objects
            .filter(
                task=task,
                segment_type=WorkOrderTaskTimeSegment.SegmentType.PAUSE,
            )
            .first()
        )

        self.assertIsNotNone(pause_segment)
        self.assertEqual(
            pause_segment.reason_code,
            "WAITING_FOR_SPARE_PART",
        )
        self.assertIsNone(pause_segment.ended_at)

        response = self.client.post(
            reverse(
                "maintenance:task_resume",
                kwargs={"pk": task.pk},
            )
        )

        self.assertRedirects(
            response,
            reverse(
                "maintenance:task_detail",
                kwargs={"pk": task.pk},
            ),
        )

        task.refresh_from_db()

        self.assertEqual(
            task.status,
            WorkOrderTask.Status.IN_PROGRESS,
        )

        pause_segment.refresh_from_db()

        self.assertIsNotNone(pause_segment.ended_at)

        open_work_segment = (
            WorkOrderTaskTimeSegment.objects
            .filter(
                task=task,
                segment_type=WorkOrderTaskTimeSegment.SegmentType.WORK,
                ended_at__isnull=True,
            )
            .first()
        )

        self.assertIsNotNone(open_work_segment)

        completion_note = (
            "تست کامل چرخه عملیات فعالیت با موفقیت انجام شد."
        )

        response = self.client.post(
            reverse(
                "maintenance:task_complete",
                kwargs={"pk": task.pk},
            ),
            {
                "completion_note": completion_note,
            },
        )

        self.assertRedirects(
            response,
            reverse(
                "maintenance:task_detail",
                kwargs={"pk": task.pk},
            ),
        )

        task.refresh_from_db()

        self.assertEqual(
            task.status,
            WorkOrderTask.Status.COMPLETED,
        )

        self.assertEqual(
            task.completed_by,
            self.user,
        )

        self.assertIsNotNone(task.completed_at)
        self.assertIsNotNone(task.actual_end)
        self.assertEqual(
            task.completion_note,
            completion_note,
        )

        open_segment_exists = (
            WorkOrderTaskTimeSegment.objects
            .filter(
                task=task,
                ended_at__isnull=True,
            )
            .exists()
        )

        self.assertFalse(open_segment_exists)

    def test_task_execution_report_create_page(self):
        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="UI Execution Report Test Task",
            planned_duration_minutes=30,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        response = self.client.get(
            reverse(
                "maintenance:task_execution_report_create",
                kwargs={"pk": task.pk},
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            "ثبت گزارش اجرای فعالیت",
        )
        self.assertContains(
            response,
            "شرح کار انجام‌شده",
        )
        self.assertContains(
            response,
            "یافته‌ها و مشاهدات",
        )

    def test_create_task_execution_report(self):
        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="UI Execution Report Create Test Task",
            planned_duration_minutes=30,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        response = self.client.post(
            reverse(
                "maintenance:task_execution_report_create",
                kwargs={"pk": task.pk},
            ),
            {
                "work_performed": "بازرسی و تعویض آب‌بند پمپ انجام شد.",
                "findings": "آب‌بند قبلی فرسوده بود.",
                "failure_mode": "",
                "failure_mechanism": "",
                "failure_cause": "",
                "failure_effect": "",
                "maintenance_action": "",
                "equipment_condition_after": "آماده بهره‌برداری",
            },
        )

        self.assertRedirects(
            response,
            reverse(
                "maintenance:task_detail",
                kwargs={"pk": task.pk},
            ),
        )

        report = WorkOrderTaskExecutionReport.objects.get(
            task=task,
        )

        self.assertEqual(
            report.reported_by,
            self.user,
        )

        self.assertEqual(
            report.work_performed,
            "بازرسی و تعویض آب‌بند پمپ انجام شد.",
        )

        self.assertEqual(
            report.findings,
            "آب‌بند قبلی فرسوده بود.",
        )

        self.assertEqual(
            report.equipment_condition_after,
            "آماده بهره‌برداری",
        )

        self.assertTrue(
            report.report_number,
        )

        self.assertTrue(
            report.report_number.startswith("ER-"),
        )

    def test_create_task_execution_report_requires_work_performed(self):
        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="UI Execution Report Validation Test Task",
            planned_duration_minutes=30,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        response = self.client.post(
            reverse(
                "maintenance:task_execution_report_create",
                kwargs={"pk": task.pk},
            ),
            {
                "work_performed": "",
                "findings": "یافته آزمایشی",
                "failure_mode": "",
                "failure_mechanism": "",
                "failure_cause": "",
                "failure_effect": "",
                "maintenance_action": "",
                "equipment_condition_after": "",
            },
        )

        self.assertEqual(response.status_code, 200)

        self.assertContains(
            response,
            "این فیلد الزامی است",
        )

        self.assertFalse(
            WorkOrderTaskExecutionReport.objects.filter(
                task=task,
            ).exists()
        )

    def test_task_execution_report_create_denied_without_site_access(self):
        unauthorized_user = User.objects.create_user(
            username="ui_execution_report_no_access",
            password="test-password-123",
        )

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="UI Execution Report Access Test Task",
            planned_duration_minutes=30,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        self.client.force_login(unauthorized_user)

        response = self.client.get(
            reverse(
                "maintenance:task_execution_report_create",
                kwargs={"pk": task.pk},
            )
        )

        self.assertEqual(response.status_code, 403)

    def test_execution_report_rejects_wrong_taxonomy_type(self):
        failure_mode = TaxonomyCode.objects.create(
            taxonomy_type=TaxonomyCode.TaxonomyType.FAILURE_MODE,
            code="FM-001",
            name="خرابی آزمایشی",
        )

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="UI Taxonomy Validation Test Task",
            planned_duration_minutes=30,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        report = WorkOrderTaskExecutionReport(
            task=task,
            report_number="ER-TEST-001",
            reported_by=self.user,
            work_performed="بازرسی آزمایشی انجام شد.",
            failure_cause=failure_mode,
        )

        with self.assertRaises(ValidationError):
            report.full_clean()

    def test_execution_report_accepts_correct_taxonomy_types(self):
        failure_mode = TaxonomyCode.objects.create(
            taxonomy_type=TaxonomyCode.TaxonomyType.FAILURE_MODE,
            code="FM-001",
            name="خرابی آزمایشی",
        )

        failure_mechanism = TaxonomyCode.objects.create(
            taxonomy_type=TaxonomyCode.TaxonomyType.FAILURE_MECHANISM,
            code="FME-001",
            name="مکانیزم خرابی آزمایشی",
        )

        failure_cause = TaxonomyCode.objects.create(
            taxonomy_type=TaxonomyCode.TaxonomyType.FAILURE_CAUSE,
            code="FC-001",
            name="علت خرابی آزمایشی",
        )

        failure_effect = TaxonomyCode.objects.create(
            taxonomy_type=TaxonomyCode.TaxonomyType.FAILURE_EFFECT,
            code="FE-001",
            name="اثر خرابی آزمایشی",
        )

        failure_action = TaxonomyCode.objects.create(
            taxonomy_type=TaxonomyCode.TaxonomyType.FAILURE_ACTION,
            code="FA-001",
            name="اقدام تعمیراتی آزمایشی",
        )

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="UI Valid Taxonomy Test Task",
            planned_duration_minutes=30,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        report = WorkOrderTaskExecutionReport(
            task=task,
            report_number="ER-TEST-002",
            reported_by=self.user,
            work_performed="بازرسی و تعمیر آزمایشی انجام شد.",
            failure_mode=failure_mode,
            failure_mechanism=failure_mechanism,
            failure_cause=failure_cause,
            failure_effect=failure_effect,
            maintenance_action=failure_action,
        )

        report.full_clean()

    def test_execution_report_form_rejects_wrong_taxonomy_type(self):
        failure_mode = TaxonomyCode.objects.create(
            taxonomy_type=TaxonomyCode.TaxonomyType.FAILURE_MODE,
            code="FM-UI-001",
            name="خرابی UI آزمایشی",
        )

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="UI Taxonomy Form Validation Test Task",
            planned_duration_minutes=30,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        response = self.client.post(
            reverse(
                "maintenance:task_execution_report_create",
                kwargs={"pk": task.pk},
            ),
            {
                "work_performed": "تست validation Taxonomy",
                "findings": "",
                "failure_mode": "",
                "failure_mechanism": "",
                "failure_cause": str(failure_mode.pk),
                "failure_effect": "",
                "maintenance_action": "",
                "equipment_condition_after": "",
            },
        )

        self.assertEqual(response.status_code, 200)

        self.assertFalse(
            WorkOrderTaskExecutionReport.objects.filter(
                task=task,
            ).exists()
        )

    def test_execution_report_form_shows_active_taxonomies_by_type(self):
        failure_mode = TaxonomyCode.objects.create(
            taxonomy_type=TaxonomyCode.TaxonomyType.FAILURE_MODE,
            code="FM-UI-001",
            name="خرابی پمپ",
            is_active=True,
        )

        inactive_failure_mode = TaxonomyCode.objects.create(
            taxonomy_type=TaxonomyCode.TaxonomyType.FAILURE_MODE,
            code="FM-UI-002",
            name="خرابی غیرفعال",
            is_active=False,
        )

        failure_cause = TaxonomyCode.objects.create(
            taxonomy_type=TaxonomyCode.TaxonomyType.FAILURE_CAUSE,
            code="FC-UI-001",
            name="عدم روانکاری",
            is_active=True,
        )

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="UI Taxonomy Display Test Task",
            planned_duration_minutes=30,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        response = self.client.get(
            reverse(
                "maintenance:task_execution_report_create",
                kwargs={"pk": task.pk},
            )
        )

        self.assertEqual(response.status_code, 200)

        self.assertContains(
            response,
            "FM-UI-001 - خرابی پمپ",
        )

        self.assertContains(
            response,
            "FC-UI-001 - عدم روانکاری",
        )

        self.assertNotContains(
            response,
            "FM-UI-002 - خرابی غیرفعال",
        )

    def test_execution_report_form_shows_equipment_condition_choices(self):
        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="UI Equipment Condition Test Task",
            planned_duration_minutes=30,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        response = self.client.get(
            reverse(
                "maintenance:task_execution_report_create",
                kwargs={"pk": task.pk},
            )
        )

        self.assertEqual(response.status_code, 200)

        self.assertContains(
            response,
            "قابل بهره‌برداری",
        )

        self.assertContains(
            response,
            "قابل بهره‌برداری با محدودیت",
        )

        self.assertContains(
            response,
            "خارج از سرویس",
        )

        self.assertContains(
            response,
            "نیازمند پایش",
        )

    def test_execution_report_saves_equipment_condition_after(self):
        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="UI Equipment Condition Save Test Task",
            planned_duration_minutes=30,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        response = self.client.post(
            reverse(
                "maintenance:task_execution_report_create",
                kwargs={"pk": task.pk},
            ),
            {
                "work_performed": "تعویض آب‌بند و تست عملکرد انجام شد.",
                "findings": "آب‌بند قبلی فرسوده بود.",
                "failure_mode": "",
                "failure_mechanism": "",
                "failure_cause": "",
                "failure_effect": "",
                "maintenance_action": "",
                "equipment_condition_after": "OPERATIONAL",
            },
        )

        self.assertRedirects(
            response,
            reverse(
                "maintenance:task_detail",
                kwargs={"pk": task.pk},
            ),
        )

        report = WorkOrderTaskExecutionReport.objects.get(
            task=task,
        )

        self.assertEqual(
            report.equipment_condition_after,
            "OPERATIONAL",
        )

    def test_supervisor_can_approve_execution_report(self):
        from maintenance.services import (
            review_task_execution_report_by_supervisor,
        )

        permission = Permission.objects.get(
            codename="view_task_performance_report",
            content_type__app_label="maintenance",
        )
        self.user.user_permissions.add(permission)

        self.work_order.maintenance_supervisor = self.user
        self.work_order.save(update_fields=["maintenance_supervisor"])

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="Supervisor Approval Test",
            planned_duration_minutes=30,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        report = WorkOrderTaskExecutionReport.objects.create(
            task=task,
            report_number="ER-SUP-001",
            reported_by=self.user,
            work_performed="تعمیر و بازرسی انجام شد.",
        )

        result = review_task_execution_report_by_supervisor(
            report_id=report.pk,
            actor=self.user,
            approve=True,
        )

        report.refresh_from_db()

        self.assertEqual(
            report.status,
            WorkOrderTaskExecutionReport.Status.SUPERVISOR_APPROVED,
        )
        self.assertEqual(report.supervisor_reviewed_by, self.user)
        self.assertIsNotNone(report.supervisor_reviewed_at)

    def test_supervisor_can_return_execution_report(self):
        from maintenance.services import (
            review_task_execution_report_by_supervisor,
        )

        permission = Permission.objects.get(
            codename="view_task_performance_report",
            content_type__app_label="maintenance",
        )
        self.user.user_permissions.add(permission)

        self.work_order.maintenance_supervisor = self.user
        self.work_order.save(update_fields=["maintenance_supervisor"])

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="Supervisor Return Test",
            planned_duration_minutes=30,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        report = WorkOrderTaskExecutionReport.objects.create(
            task=task,
            report_number="ER-SUP-002",
            reported_by=self.user,
            work_performed="تعمیر انجام شد.",
        )

        review_task_execution_report_by_supervisor(
            report_id=report.pk,
            actor=self.user,
            approve=False,
            comment="لطفاً جزئیات تعمیر را کامل کنید.",
        )

        report.refresh_from_db()

        self.assertEqual(
            report.status,
            WorkOrderTaskExecutionReport.Status.SUPERVISOR_RETURNED,
        )
        self.assertEqual(
            report.supervisor_comment,
            "لطفاً جزئیات تعمیر را کامل کنید.",
        )

    def test_supervisor_cannot_return_report_without_comment(self):
        from maintenance.services import (
            review_task_execution_report_by_supervisor,
        )

        permission = Permission.objects.get(
            codename="view_task_performance_report",
            content_type__app_label="maintenance",
        )
        self.user.user_permissions.add(permission)

        self.work_order.maintenance_supervisor = self.user
        self.work_order.save(update_fields=["maintenance_supervisor"])

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="Supervisor Empty Comment Test",
            planned_duration_minutes=30,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        report = WorkOrderTaskExecutionReport.objects.create(
            task=task,
            report_number="ER-SUP-003",
            reported_by=self.user,
            work_performed="تعمیر انجام شد.",
        )

        with self.assertRaises(ValidationError):
            review_task_execution_report_by_supervisor(
                report_id=report.pk,
                actor=self.user,
                approve=False,
                comment="",
            )

        report.refresh_from_db()

        self.assertEqual(
            report.status,
            WorkOrderTaskExecutionReport.Status.SUBMITTED,
        )

    def test_final_approver_can_approve_execution_report(self):
        from maintenance.services import (
            review_task_execution_report_by_final_approver,
        )

        permission = Permission.objects.get(
            codename="view_task_performance_report",
            content_type__app_label="maintenance",
        )
        self.user.user_permissions.add(permission)

        self.work_order.final_approver = self.user
        self.work_order.save(update_fields=["final_approver"])

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="Final Approval Test",
            planned_duration_minutes=30,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        report = WorkOrderTaskExecutionReport.objects.create(
            task=task,
            report_number="ER-FINAL-001",
            reported_by=self.user,
            work_performed="تعمیر و بازرسی انجام شد.",
            status=WorkOrderTaskExecutionReport.Status.SUPERVISOR_APPROVED,
        )

        review_task_execution_report_by_final_approver(
            report_id=report.pk,
            actor=self.user,
            approve=True,
        )

        report.refresh_from_db()

        self.assertEqual(
            report.status,
            WorkOrderTaskExecutionReport.Status.FINAL_APPROVED,
        )
        self.assertEqual(report.final_reviewed_by, self.user)
        self.assertIsNotNone(report.final_reviewed_at) 

    def test_final_approver_can_return_execution_report(self):
        from maintenance.services import (
            review_task_execution_report_by_final_approver,
        )

        permission = Permission.objects.get(
            codename="view_task_performance_report",
            content_type__app_label="maintenance",
        )
        self.user.user_permissions.add(permission)

        self.work_order.final_approver = self.user
        self.work_order.save(update_fields=["final_approver"])

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="Final Return Test",
            planned_duration_minutes=30,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        report = WorkOrderTaskExecutionReport.objects.create(
            task=task,
            report_number="ER-FINAL-002",
            reported_by=self.user,
            work_performed="تعمیر انجام شد.",
            status=WorkOrderTaskExecutionReport.Status.SUPERVISOR_APPROVED,
        )

        review_task_execution_report_by_final_approver(
            report_id=report.pk,
            actor=self.user,
            approve=False,
            comment="لطفاً مستندات تعمیر را تکمیل کنید.",
        )

        report.refresh_from_db()

        self.assertEqual(
            report.status,
            WorkOrderTaskExecutionReport.Status.FINAL_RETURNED,
        )
        self.assertEqual(
            report.final_comment,
            "لطفاً مستندات تعمیر را تکمیل کنید.",
        )
        self.assertEqual(report.final_reviewed_by, self.user)
        self.assertIsNotNone(report.final_reviewed_at)       

    def test_final_approver_cannot_return_report_without_comment(self):
        from maintenance.services import (
            review_task_execution_report_by_final_approver,
        )

        permission = Permission.objects.get(
            codename="view_task_performance_report",
            content_type__app_label="maintenance",
        )
        self.user.user_permissions.add(permission)

        self.work_order.final_approver = self.user
        self.work_order.save(update_fields=["final_approver"])

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="Final Empty Comment Test",
            planned_duration_minutes=30,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        report = WorkOrderTaskExecutionReport.objects.create(
            task=task,
            report_number="ER-FINAL-003",
            reported_by=self.user,
            work_performed="تعمیر انجام شد.",
            status=WorkOrderTaskExecutionReport.Status.SUPERVISOR_APPROVED,
        )

        with self.assertRaises(ValidationError):
            review_task_execution_report_by_final_approver(
                report_id=report.pk,
                actor=self.user,
                approve=False,
                comment="",
            )

        report.refresh_from_db()

        self.assertEqual(
            report.status,
            WorkOrderTaskExecutionReport.Status.SUPERVISOR_APPROVED,
        )    

    def test_final_approver_cannot_review_unapproved_report(self):
        from maintenance.services import (
            review_task_execution_report_by_final_approver,
        )

        permission = Permission.objects.get(
            codename="view_task_performance_report",
            content_type__app_label="maintenance",
        )
        self.user.user_permissions.add(permission)

        self.work_order.final_approver = self.user
        self.work_order.save(update_fields=["final_approver"])

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="Unapproved Report Test",
            planned_duration_minutes=30,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        report = WorkOrderTaskExecutionReport.objects.create(
            task=task,
            report_number="ER-FINAL-005",
            reported_by=self.user,
            work_performed="تعمیر انجام شد.",
            status=WorkOrderTaskExecutionReport.Status.SUBMITTED,
        )

        with self.assertRaises(ValidationError):
            review_task_execution_report_by_final_approver(
                report_id=report.pk,
                actor=self.user,
                approve=True,
            )

        report.refresh_from_db()

        self.assertEqual(
            report.status,
            WorkOrderTaskExecutionReport.Status.SUBMITTED,
        )

    def test_final_approver_cannot_review_without_site_access(self):
        from maintenance.services import (
            review_task_execution_report_by_final_approver,
        )

        permission = Permission.objects.get(
            codename="view_task_performance_report",
            content_type__app_label="maintenance",
        )

        unauthorized_user = User.objects.create_user(
            username="final_approver_no_site_access",
            password="test-password-123",
        )
        unauthorized_user.user_permissions.add(permission)

        self.work_order.final_approver = unauthorized_user
        self.work_order.save(update_fields=["final_approver"])

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="Final Approval Site Access Test",
            planned_duration_minutes=30,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        report = WorkOrderTaskExecutionReport.objects.create(
            task=task,
            report_number="ER-FINAL-006",
            reported_by=self.user,
            work_performed="تعمیر انجام شد.",
            status=WorkOrderTaskExecutionReport.Status.SUPERVISOR_APPROVED,
        )

        with self.assertRaises(ValidationError):
            review_task_execution_report_by_final_approver(
                report_id=report.pk,
                actor=unauthorized_user,
                approve=True,
            )

        report.refresh_from_db()

        self.assertEqual(
            report.status,
            WorkOrderTaskExecutionReport.Status.SUPERVISOR_APPROVED,
        )

    def test_work_order_closure_requires_final_approved_execution_report(self):
        from maintenance.services import (
            close_work_order,
        )

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="Closure Validation Test Task",
            planned_duration_minutes=30,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        with self.assertRaises(ValidationError):
            close_work_order(
                self.work_order,
                actor=self.user,
            )

        self.work_order.refresh_from_db()

        self.assertEqual(
            self.work_order.status,
            WorkOrder.Status.COMPLETED,
        )

        task.status = WorkOrderTask.Status.COMPLETED
        task.save(update_fields=["status"])

        with self.assertRaises(ValidationError):
            close_work_order(
                self.work_order,
                actor=self.user,
            )

        self.work_order.refresh_from_db()

        self.assertEqual(
            self.work_order.status,
            WorkOrder.Status.COMPLETED,
        )

        report = WorkOrderTaskExecutionReport.objects.create(
            task=task,
            report_number="ER-CLOSURE-001",
            reported_by=self.user,
            work_performed="تعمیر و بازرسی انجام شد.",
            status=WorkOrderTaskExecutionReport.Status.SUBMITTED,
        )

        with self.assertRaises(ValidationError):
            close_work_order(
                self.work_order,
                actor=self.user,
            )

        self.work_order.refresh_from_db()

        self.assertEqual(
            self.work_order.status,
            WorkOrder.Status.COMPLETED,
        )

        report.status = WorkOrderTaskExecutionReport.Status.FINAL_APPROVED
        report.save(update_fields=["status"])

        result = close_work_order(
            self.work_order,
            actor=self.user,
            comment="تست بستن موفق دستور کار",
        )

        result.refresh_from_db()

        self.assertEqual(
            result.status,
            WorkOrder.Status.CLOSED,
        )

        history = WorkOrderStatusHistory.objects.filter(
            work_order=self.work_order,
            from_status=WorkOrder.Status.COMPLETED,
            to_status=WorkOrder.Status.CLOSED,
        ).order_by("-created_at").first()

        self.assertIsNotNone(history)
        self.assertEqual(history.changed_by, self.user)
        self.assertEqual(
            history.comment,
            "تست بستن موفق دستور کار",
        )
    def test_other_user_cannot_approve_execution_report(self):
        from maintenance.services import (
            review_task_execution_report_by_final_approver,
        )

        permission = Permission.objects.get(
            codename="view_task_performance_report",
            content_type__app_label="maintenance",
        )
        self.user.user_permissions.add(permission)

        other_user = User.objects.create_user(
            username="other_final_approver",
            password="test-password-123",
        )
        other_user.user_permissions.add(permission)

        self.work_order.final_approver = self.user
        self.work_order.save(update_fields=["final_approver"])

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="Unauthorized Final Approval Test",
            planned_duration_minutes=30,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        report = WorkOrderTaskExecutionReport.objects.create(
            task=task,
            report_number="ER-FINAL-004",
            reported_by=self.user,
            work_performed="تعمیر انجام شد.",
            status=WorkOrderTaskExecutionReport.Status.SUPERVISOR_APPROVED,
        )

        with self.assertRaises(ValidationError):
            review_task_execution_report_by_final_approver(
                report_id=report.pk,
                actor=other_user,
                approve=True,
            )

        report.refresh_from_db()

        self.assertEqual(
            report.status,
            WorkOrderTaskExecutionReport.Status.SUPERVISOR_APPROVED,
        )

    def test_work_order_closure_requires_final_approved_execution_report(self):
        from maintenance.services import close_work_order

        # Work Order را در وضعیت COMPLETED قرار می‌دهیم
        # تا validation مربوط به Task و گزارش را مستقل آزمایش کنیم.
        self.work_order.status = WorkOrder.Status.COMPLETED
        self.work_order.save(update_fields=["status"])

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="Closure Validation Test Task",
            planned_duration_minutes=30,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        # 1. Task کامل نشده است.
        with self.assertRaises(ValidationError):
            close_work_order(
                self.work_order,
                actor=self.user,
            )

        self.work_order.refresh_from_db()

        self.assertEqual(
            self.work_order.status,
            WorkOrder.Status.COMPLETED,
        )

        # 2. Task کامل شده، اما هیچ گزارش اجرایی ندارد.
        task.status = WorkOrderTask.Status.COMPLETED
        task.save(update_fields=["status"])

        with self.assertRaises(ValidationError):
            close_work_order(
                self.work_order,
                actor=self.user,
            )

        self.work_order.refresh_from_db()

        self.assertEqual(
            self.work_order.status,
            WorkOrder.Status.COMPLETED,
        )

        # 3. گزارش وجود دارد، اما هنوز تأیید نهایی نشده است.
        report = WorkOrderTaskExecutionReport.objects.create(
            task=task,
            report_number="ER-CLOSURE-001",
            reported_by=self.user,
            work_performed="تعمیر و بازرسی انجام شد.",
            status=WorkOrderTaskExecutionReport.Status.SUBMITTED,
        )

        with self.assertRaises(ValidationError):
            close_work_order(
                self.work_order,
                actor=self.user,
            )

        self.work_order.refresh_from_db()

        self.assertEqual(
            self.work_order.status,
            WorkOrder.Status.COMPLETED,
        )

        # 4. گزارش تأیید نهایی شده است.
        report.status = WorkOrderTaskExecutionReport.Status.FINAL_APPROVED
        report.save(update_fields=["status"])

        result = close_work_order(
            self.work_order,
            actor=self.user,
            comment="تست بستن موفق دستور کار",
        )

        result.refresh_from_db()

        self.assertEqual(
            result.status,
            WorkOrder.Status.CLOSED,
        )

        history = (
            WorkOrderStatusHistory.objects
            .filter(
                work_order=self.work_order,
                from_status=WorkOrder.Status.COMPLETED,
                to_status=WorkOrder.Status.CLOSED,
            )
            .order_by("-created_at")
            .first()
        )

        self.assertIsNotNone(history)
        self.assertEqual(history.changed_by, self.user)
        self.assertEqual(
            history.comment,
            "تست بستن موفق دستور کار",
        )
    def test_execution_report_complete_multi_round_workflow(self):
        from maintenance.services import (
            create_task_execution_report,
            review_task_execution_report_by_supervisor,
            review_task_execution_report_by_final_approver,
        )

        permission = Permission.objects.get(
            codename="view_task_performance_report",
            content_type__app_label="maintenance",
        )
        self.user.user_permissions.add(permission)

        self.work_order.maintenance_supervisor = self.user
        self.work_order.final_approver = self.user
        self.work_order.save(
            update_fields=[
                "maintenance_supervisor",
                "final_approver",
            ]
        )

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="Complete Multi Round Workflow Test",
            planned_duration_minutes=30,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        report_data = {
            "work_performed": "بازرسی و تعمیر تجهیز انجام شد.",
            "findings": "نیاز به تکمیل جزئیات گزارش وجود داشت.",
            "equipment_condition_after": "OPERATIONAL",
        }

        # دور اول: ثبت گزارش
        report_1 = create_task_execution_report(
            task=task,
            actor=self.user,
            cleaned_data=report_data,
        )

        self.assertEqual(report_1.submission_round, 1)
        self.assertEqual(
            report_1.status,
            WorkOrderTaskExecutionReport.Status.SUBMITTED,
        )

        # برگشت گزارش توسط سرپرست
        review_task_execution_report_by_supervisor(
            report_id=report_1.pk,
            actor=self.user,
            approve=False,
            comment="لطفاً جزئیات بیشتری ارائه کنید.",
        )

        report_1.refresh_from_db()

        self.assertEqual(
            report_1.status,
            WorkOrderTaskExecutionReport.Status.SUPERVISOR_RETURNED,
        )

        # دور دوم: ثبت مجدد گزارش
        report_2 = create_task_execution_report(
            task=task,
            actor=self.user,
            cleaned_data=report_data,
        )

        self.assertEqual(report_2.submission_round, 2)

        # تأیید سرپرست
        review_task_execution_report_by_supervisor(
            report_id=report_2.pk,
            actor=self.user,
            approve=True,
        )

        report_2.refresh_from_db()

        self.assertEqual(
            report_2.status,
            WorkOrderTaskExecutionReport.Status.SUPERVISOR_APPROVED,
        )

        # برگشت توسط تأییدکننده نهایی
        review_task_execution_report_by_final_approver(
            report_id=report_2.pk,
            actor=self.user,
            approve=False,
            comment="مستندات نهایی باید تکمیل شوند.",
        )

        report_2.refresh_from_db()

        self.assertEqual(
            report_2.status,
            WorkOrderTaskExecutionReport.Status.FINAL_RETURNED,
        )

        # دور سوم: ثبت مجدد گزارش
        report_3 = create_task_execution_report(
            task=task,
            actor=self.user,
            cleaned_data=report_data,
        )

        self.assertEqual(report_3.submission_round, 3)

        # تأیید سرپرست در دور سوم
        review_task_execution_report_by_supervisor(
            report_id=report_3.pk,
            actor=self.user,
            approve=True,
        )

        # تأیید نهایی
        review_task_execution_report_by_final_approver(
            report_id=report_3.pk,
            actor=self.user,
            approve=True,
        )

        report_3.refresh_from_db()

        self.assertEqual(
            report_3.status,
            WorkOrderTaskExecutionReport.Status.FINAL_APPROVED,
        )
        self.assertEqual(report_3.submission_round, 3)
        self.assertEqual(report_3.final_reviewed_by, self.user)
        self.assertIsNotNone(report_3.final_reviewed_at)

        # پس از تأیید نهایی، ثبت گزارش جدید نباید مجاز باشد.
        with self.assertRaises(ValidationError):
            create_task_execution_report(
                task=task,
                actor=self.user,
                cleaned_data=report_data,
            )

        self.assertEqual(
            WorkOrderTaskExecutionReport.objects.filter(
                task=task,
            ).count(),
            3,
        )

    def test_work_order_closure_requires_final_approval_for_every_task(self):
        from maintenance.services import close_work_order

        self.work_order.status = WorkOrder.Status.COMPLETED
        self.work_order.save(update_fields=["status"])

        task_1 = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="Closure Task 1",
            planned_duration_minutes=30,
            assigned_to=self.user,
            status=WorkOrderTask.Status.COMPLETED,
        )

        task_2 = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=2,
            title="Closure Task 2",
            planned_duration_minutes=45,
            assigned_to=self.user,
            status=WorkOrderTask.Status.COMPLETED,
        )

        WorkOrderTaskExecutionReport.objects.create(
            task=task_1,
            report_number="ER-CLOSURE-MULTI-001",
            reported_by=self.user,
            work_performed="تعمیر و بازرسی وظیفه اول انجام شد.",
            status=WorkOrderTaskExecutionReport.Status.FINAL_APPROVED,
        )

        with self.assertRaises(ValidationError):
            close_work_order(
                self.work_order,
                actor=self.user,
            )

        self.work_order.refresh_from_db()

        self.assertEqual(
            self.work_order.status,
            WorkOrder.Status.COMPLETED,
        )

    def test_work_order_closure_rejects_final_report_with_whitespace_work_performed(self):
        from maintenance.services import close_work_order

        self.work_order.status = WorkOrder.Status.COMPLETED
        self.work_order.save(update_fields=["status"])

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="Closure Empty Report Test",
            planned_duration_minutes=30,
            assigned_to=self.user,
            status=WorkOrderTask.Status.COMPLETED,
        )

        WorkOrderTaskExecutionReport.objects.create(
            task=task,
            report_number="ER-CLOSURE-EMPTY-001",
            reported_by=self.user,
            work_performed="   ",
            status=WorkOrderTaskExecutionReport.Status.FINAL_APPROVED,
        )

        with self.assertRaises(ValidationError):
            close_work_order(
                self.work_order,
                actor=self.user,
            )

        self.work_order.refresh_from_db()

        self.assertEqual(
            self.work_order.status,
            WorkOrder.Status.COMPLETED,
        )    


    def test_task_labor_entry_create_page(self):
        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="ثبت کارکرد آزمایشی",
            planned_duration_minutes=60,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        response = self.client.get(
            reverse(
                "maintenance:task_labor_entry_create",
                kwargs={"pk": task.pk},
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ثبت نفر و زمان کار")
        self.assertContains(response, "مدت کار")
        self.assertContains(response, "نرخ ساعتی")

    def test_create_task_labor_entry(self):
        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="فعالیت ثبت کارکرد",
            planned_duration_minutes=120,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        response = self.client.post(
            reverse(
                "maintenance:task_labor_entry_create",
                kwargs={"pk": task.pk},
            ),
            {
                "start_time": "2026-11-23T08:00",
                "end_time": "2026-11-23T12:00",
                "hours": "4.00",
                "hourly_rate": "2500000.00",
                "description": "بازرسی و تعمیر پمپ",
            },
        )

        self.assertEqual(response.status_code, 302)

        entry = WorkOrderTaskLaborEntry.objects.get(
            task=task,
        )

        self.assertEqual(entry.user, self.user)
        self.assertEqual(entry.hours, Decimal("4.00"))
        self.assertEqual(
            entry.hourly_rate,
            Decimal("2500000.00"),
        )
        self.assertEqual(
            entry.total_cost,
            Decimal("10000000.00"),
        )

    def test_labor_entry_total_cost(self):
        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="محاسبه هزینه Labor",
            planned_duration_minutes=60,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        entry = WorkOrderTaskLaborEntry.objects.create(
            task=task,
            user=self.user,
            hours=Decimal("3.50"),
            hourly_rate=Decimal("2000000.00"),
            description="تست محاسبه هزینه",
        )

        self.assertEqual(
            entry.total_cost,
            Decimal("7000000.00"),
        )    

    def test_labor_entry_rejects_negative_hours(self):
        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="تست ساعت منفی",
            planned_duration_minutes=60,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        entry = WorkOrderTaskLaborEntry(
            task=task,
            user=self.user,
            hours=Decimal("-1.00"),
            hourly_rate=Decimal("1000000.00"),
        )

        with self.assertRaises(ValidationError):
            entry.full_clean()    

    def test_labor_entry_rejects_negative_hourly_rate(self):
        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="تست نرخ منفی",
            planned_duration_minutes=60,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        entry = WorkOrderTaskLaborEntry(
            task=task,
            user=self.user,
            hours=Decimal("2.00"),
            hourly_rate=Decimal("-1000000.00"),
        )

        with self.assertRaises(ValidationError):
            entry.full_clean()

    def test_labor_entry_rejects_end_before_start(self):
        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="تست ترتیب زمان",
            planned_duration_minutes=60,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        entry = WorkOrderTaskLaborEntry(
            task=task,
            user=self.user,
            start_time="2026-11-23T12:00",
            end_time="2026-11-23T10:00",
            hours=Decimal("2.00"),
            hourly_rate=Decimal("1000000.00"),
        )

        with self.assertRaises(ValidationError):
            entry.full_clean()        

    def test_task_detail_displays_labor_entries(self):
        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="فعالیت نمایش کارکرد",
            planned_duration_minutes=120,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        WorkOrderTaskLaborEntry.objects.create(
            task=task,
            user=self.user,
            hours=Decimal("4.00"),
            hourly_rate=Decimal("2500000.00"),
            description="تعمیر و تنظیم پمپ",
        )

        response = self.client.get(
            reverse(
                "maintenance:task_detail",
                kwargs={"pk": task.pk},
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "کارکرد نفرات")
        self.assertContains(response, "4.00")
        self.assertContains(response, "2500000")
        self.assertContains(response, "10000000")
        self.assertContains(response, "تعمیر و تنظیم پمپ")        

    def test_task_material_entry_create_page(self):
        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="ثبت مصرف ماده آزمایشی",
            planned_duration_minutes=60,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        response = self.client.get(
            reverse(
                "maintenance:task_material_entry_create",
                kwargs={"pk": task.pk},
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ثبت مصرف ماده / قطعه")
        self.assertContains(response, "کد ماده / قطعه")
        self.assertContains(response, "نام ماده / قطعه")
        self.assertContains(response, "مقدار")
        self.assertContains(response, "قیمت واحد")

    def test_create_task_material_entry(self):
        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="فعالیت مصرف ماده",
            planned_duration_minutes=60,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        response = self.client.post(
            reverse(
                "maintenance:task_material_entry_create",
                kwargs={"pk": task.pk},
            ),
            {
                "material_code": "MAT-001",
                "material_name": "یاتاقان پمپ",
                "quantity": "2.000",
                "unit": "عدد",
                "unit_cost": "3500000.00",
                "description": "تعویض دو عدد یاتاقان",
            },
        )

        self.assertEqual(response.status_code, 302)

        entry = WorkOrderTaskMaterialEntry.objects.get(
            task=task,
        )

        self.assertEqual(
            entry.material_code,
            "MAT-001",
        )

        self.assertEqual(
            entry.material_name,
            "یاتاقان پمپ",
        )

        self.assertEqual(
            entry.quantity,
            Decimal("2.000"),
        )

        self.assertEqual(
            entry.unit_cost,
            Decimal("3500000.00"),
        )

        self.assertEqual(
            entry.total_cost,
            Decimal("7000000.00"),
        )

    def test_material_entry_total_cost(self):
        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="محاسبه هزینه ماده",
            planned_duration_minutes=60,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        entry = WorkOrderTaskMaterialEntry.objects.create(
            task=task,
            material_code="MAT-002",
            material_name="واشر",
            quantity=Decimal("5.000"),
            unit="عدد",
            unit_cost=Decimal("120000.00"),
        )

        self.assertEqual(
            entry.total_cost,
            Decimal("600000.00"),
        )    

    def test_material_entry_rejects_negative_quantity(self):
        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="تست مقدار منفی",
            planned_duration_minutes=60,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        entry = WorkOrderTaskMaterialEntry(
            task=task,
            material_code="MAT-003",
            material_name="ماده آزمایشی",
            quantity=Decimal("-1.000"),
            unit="عدد",
            unit_cost=Decimal("100000.00"),
        )

        with self.assertRaises(ValidationError):
            entry.full_clean()

    def test_material_entry_rejects_negative_unit_cost(self):
        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="تست قیمت منفی",
            planned_duration_minutes=60,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        entry = WorkOrderTaskMaterialEntry(
            task=task,
            material_code="MAT-004",
            material_name="ماده آزمایشی",
            quantity=Decimal("2.000"),
            unit="عدد",
            unit_cost=Decimal("-100000.00"),
        )

        with self.assertRaises(ValidationError):
            entry.full_clean()

    def test_task_detail_displays_material_entries(self):
        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="فعالیت نمایش مواد",
            planned_duration_minutes=120,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        WorkOrderTaskMaterialEntry.objects.create(
            task=task,
            material_code="MAT-005",
            material_name="فیلتر روغن",
            quantity=Decimal("2.000"),
            unit="عدد",
            unit_cost=Decimal("1500000.00"),
            description="تعویض فیلتر",
        )

        response = self.client.get(
            reverse(
                "maintenance:task_detail",
                kwargs={"pk": task.pk},
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "مواد و قطعات مصرف‌شده")
        self.assertContains(response, "MAT-005")
        self.assertContains(response, "فیلتر روغن")
        self.assertContains(response, "1500000")
        self.assertContains(response, "3000000")
        self.assertContains(response, "تعویض فیلتر")        

    def test_task_tool_entry_create_page(self):
        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="ثبت ابزار آزمایشی",
            planned_duration_minutes=60,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        response = self.client.get(
            reverse(
                "maintenance:task_tool_entry_create",
                kwargs={"pk": task.pk},
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ثبت ابزار مورد استفاده")
        self.assertContains(response, "کد ابزار")
        self.assertContains(response, "نام ابزار")
        self.assertContains(response, "تعداد")
        self.assertContains(response, "واحد")

    def test_create_task_tool_entry(self):
        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="فعالیت استفاده از ابزار",
            planned_duration_minutes=60,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        response = self.client.post(
            reverse(
                "maintenance:task_tool_entry_create",
                kwargs={"pk": task.pk},
            ),
            {
                "tool_code": "TOOL-001",
                "tool_name": "آچار ترک‌متر",
                "quantity": "2.00",
                "unit": "عدد",
                "description": "استفاده برای باز و بست فلنج",
            },
        )

        self.assertEqual(response.status_code, 302)

        entry = WorkOrderTaskToolEntry.objects.get(task=task)

        self.assertEqual(entry.tool_code, "TOOL-001")
        self.assertEqual(entry.tool_name, "آچار ترک‌متر")
        self.assertEqual(entry.quantity, Decimal("2.00"))
        self.assertEqual(entry.unit, "عدد")
        self.assertEqual(
            entry.description,
            "استفاده برای باز و بست فلنج",
        )    

    def test_tool_entry_quantity(self):
        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="محاسبه تعداد ابزار",
            planned_duration_minutes=60,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        entry = WorkOrderTaskToolEntry.objects.create(
            task=task,
            tool_code="TOOL-002",
            tool_name="جک هیدرولیک",
            quantity=Decimal("3.00"),
            unit="دستگاه",
        )

        self.assertEqual(
            entry.quantity,
            Decimal("3.00"),
        )    

    def test_tool_entry_rejects_zero_quantity(self):
        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="تست مقدار صفر ابزار",
            planned_duration_minutes=60,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        entry = WorkOrderTaskToolEntry(
            task=task,
            tool_code="TOOL-003",
            tool_name="ابزار آزمایشی",
            quantity=Decimal("0.00"),
            unit="عدد",
        )

        with self.assertRaises(ValidationError):
            entry.full_clean()    

    def test_tool_entry_rejects_negative_quantity(self):
        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="تست مقدار منفی ابزار",
            planned_duration_minutes=60,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        entry = WorkOrderTaskToolEntry(
            task=task,
            tool_code="TOOL-004",
            tool_name="ابزار آزمایشی",
            quantity=Decimal("-1.00"),
            unit="عدد",
        )

        with self.assertRaises(ValidationError):
            entry.full_clean()       


    def test_task_detail_displays_tool_entries(self):
        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="فعالیت نمایش ابزار",
            planned_duration_minutes=120,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        WorkOrderTaskToolEntry.objects.create(
            task=task,
            tool_code="TOOL-005",
            tool_name="آچار هیدرولیک",
            quantity=Decimal("2.00"),
            unit="عدد",
            description="استفاده برای تعمیر پمپ",
        )

        response = self.client.get(
            reverse(
                "maintenance:task_detail",
                kwargs={"pk": task.pk},
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ابزارهای مورد استفاده")
        self.assertContains(response, "TOOL-005")
        self.assertContains(response, "آچار هیدرولیک")
        self.assertContains(response, "2.00")
        self.assertContains(response, "استفاده برای تعمیر پمپ")         

    def test_task_external_service_entry_create_page(self):
        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="ثبت خدمت خارجی آزمایشی",
            planned_duration_minutes=60,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        response = self.client.get(
            reverse(
                "maintenance:task_external_service_entry_create",
                kwargs={"pk": task.pk},
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "ثبت خدمت خارجی")
        self.assertContains(response, "ارائه‌دهنده خدمت")
        self.assertContains(response, "شرح خدمت")
        self.assertContains(response, "مقدار")
        self.assertContains(response, "هزینه واحد")
        self.assertContains(response, "شماره مرجع")

    def test_create_task_external_service_entry(self):
        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="فعالیت خدمت خارجی",
            planned_duration_minutes=60,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        response = self.client.post(
            reverse(
                "maintenance:task_external_service_entry_create",
                kwargs={"pk": task.pk},
            ),
            {
                "service_provider": "شرکت تعمیرات آریا",
                "service_description": "بالانس دینامیکی روتور",
                "quantity": "2.00",
                "unit": "خدمت",
                "unit_cost": "4500000.00",
                "reference_number": "INV-001",
                "description": "انجام بالانس در کارگاه پیمانکار",
            },
        )

        self.assertEqual(response.status_code, 302)

        entry = WorkOrderTaskExternalServiceEntry.objects.get(
            task=task
        )

        self.assertEqual(
            entry.service_provider,
            "شرکت تعمیرات آریا",
        )

        self.assertEqual(
            entry.service_description,
            "بالانس دینامیکی روتور",
        )

        self.assertEqual(
            entry.quantity,
            Decimal("2.00"),
        )

        self.assertEqual(
            entry.unit_cost,
            Decimal("4500000.00"),
        )

        self.assertEqual(
            entry.total_cost,
            Decimal("9000000.00"),
        )

        self.assertEqual(
            entry.reference_number,
            "INV-001",
        )

    def test_external_service_entry_total_cost(self):
        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="محاسبه هزینه خدمت",
            planned_duration_minutes=60,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        entry = WorkOrderTaskExternalServiceEntry.objects.create(
            task=task,
            service_provider="پیمانکار تست",
            service_description="خدمت تست",
            quantity=Decimal("3.00"),
            unit="ساعت",
            unit_cost=Decimal("250000.00"),
        )

        self.assertEqual(
            entry.total_cost,
            Decimal("750000.00"),
        )    

    def test_external_service_entry_rejects_zero_quantity(self):
        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="تست مقدار صفر خدمت",
            planned_duration_minutes=60,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        entry = WorkOrderTaskExternalServiceEntry(
            task=task,
            service_provider="پیمانکار تست",
            service_description="خدمت آزمایشی",
            quantity=Decimal("0.00"),
            unit="خدمت",
            unit_cost=Decimal("100000.00"),
        )

        with self.assertRaises(ValidationError):
            entry.full_clean()    

    def test_external_service_entry_rejects_negative_unit_cost(self):
        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="تست هزینه منفی خدمت",
            planned_duration_minutes=60,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        entry = WorkOrderTaskExternalServiceEntry(
            task=task,
            service_provider="پیمانکار تست",
            service_description="خدمت آزمایشی",
            quantity=Decimal("1.00"),
            unit="خدمت",
            unit_cost=Decimal("-100000.00"),
        )

        with self.assertRaises(ValidationError):
            entry.full_clean()        

    def test_task_detail_displays_external_service_entries(self):
        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="فعالیت نمایش خدمات خارجی",
            planned_duration_minutes=120,
            assigned_to=self.user,
            status=WorkOrderTask.Status.IN_PROGRESS,
        )

        WorkOrderTaskExternalServiceEntry.objects.create(
            task=task,
            service_provider="شرکت تعمیرات آریا",
            service_description="بالانس دینامیکی",
            quantity=Decimal("2.00"),
            unit="خدمت",
            unit_cost=Decimal("1500000.00"),
            reference_number="INV-005",
            description="انجام خدمت توسط پیمانکار",
        )

        response = self.client.get(
            reverse(
                "maintenance:task_detail",
                kwargs={"pk": task.pk},
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "خدمات خارجی")
        self.assertContains(response, "شرکت تعمیرات آریا")
        self.assertContains(response, "بالانس دینامیکی")
        self.assertContains(response, "1500000")
        self.assertContains(response, "3000000")
        self.assertContains(response, "INV-005")
        self.assertContains(
            response,
            "انجام خدمت توسط پیمانکار",
        )








class TaskPerformanceReportExportTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="export_test_user",
            password="testpass123",
        )

        self.client.force_login(self.user)

        self.permission = Permission.objects.get(
            codename="view_task_performance_report",
            content_type__app_label="maintenance",
        )

        self.user.user_permissions.add(self.permission)

    def test_export_requires_permission(self):
        self.user.user_permissions.remove(self.permission)

        response = self.client.get(
            reverse("maintenance:task_performance_report_export")
        )

        self.assertEqual(response.status_code, 403)

    def test_export_returns_excel_file(self):
        response = self.client.get(
            reverse("maintenance:task_performance_report_export")
        )

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response["Content-Type"],
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

        self.assertIn(
            "task_performance_report.xlsx",
            response["Content-Disposition"],
        )             
             