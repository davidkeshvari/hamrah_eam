from django.contrib.auth.models import Permission
from django.test import TestCase
from assets.models import (
    Equipment,
    EquipmentClass,
    EquipmentType,
    FunctionalLocation,
)
from identity.models import User, UserSiteAccess
from maintenance.models import WorkOrderTask
from organization.models import Organization, Site
from work_orders.models import WorkOrder
from django.core.exceptions import ValidationError
from maintenance.services import assign_task
from django.contrib.auth.models import Group
from maintenance.services import create_work_order_task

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

    def test_task_can_be_skipped(self):
        from maintenance.services import change_task_status

        task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=8,
            title="فعالیت قابل انجام نیست",
        )

        result = change_task_status(
            task_id=task.id,
            new_status=WorkOrderTask.Status.SKIPPED,
            actor=self.user,
            completion_note="به دلیل عدم نیاز انجام نشد.",
        )

        result.refresh_from_db()

        self.assertEqual(
            result.status,
            WorkOrderTask.Status.SKIPPED,
        )
        self.assertEqual(
            result.completion_note,
            "به دلیل عدم نیاز انجام نشد.",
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
             