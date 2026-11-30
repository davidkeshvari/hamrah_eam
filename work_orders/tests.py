
from django.test import TestCase
from django.core.exceptions import ValidationError
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission

from organization.models import Organization, Site, Department
from identity.models import UserSiteAccess, UserDepartmentAssignment

from assets.models import (
    Equipment,
    EquipmentClass,
    EquipmentType,
    FunctionalLocation,
)

from work_requests.models import (
    WorkRequest,
    WorkRequestStatusHistory,
)

from work_requests.services import (
    create_work_request,
    change_work_request_status,
)

from .models import (
    WorkOrder,
    WorkOrderStatusHistory,
)

from .services import (
    change_work_order_status,
    create_work_order,
    convert_work_request_to_work_order,
)

from work_management.services import WorkOrderService

User = get_user_model()


class WorkOrderConversionTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.organization = Organization.objects.create(
            code="WO-TEST-ORG",
            name="Work Order Test Organization",
        )

        cls.site = Site.objects.create(
            organization=cls.organization,
            code="WO-TEST-SITE",
            name="Work Order Test Site",
        )

        cls.equipment_class = EquipmentClass.objects.create(
            code="WO-TEST-PUMP",
            name="Pump",
        )

        cls.equipment_type = EquipmentType.objects.create(
            equipment_class=cls.equipment_class,
            code="WO-TEST-CENTRIFUGAL",
            name="Centrifugal Pump",
        )

        cls.functional_location = FunctionalLocation.objects.create(
            site=cls.site,
            code="WO-FLOC-01",
            name="Pump Area 1",
        )

        cls.other_functional_location = FunctionalLocation.objects.create(
            site=cls.site,
            code="WO-FLOC-02",
            name="Pump Area 2",
        )

        cls.equipment = Equipment.objects.create(
            site=cls.site,
            functional_location=cls.functional_location,
            equipment_type=cls.equipment_type,
            tag_number="WO-P-101",
            name="Pump P-101",
        )

        cls.other_equipment = Equipment.objects.create(
            site=cls.site,
            functional_location=cls.other_functional_location,
            equipment_type=cls.equipment_type,
            tag_number="WO-P-102",
            name="Pump P-102",
        )

                # -------------------------------------------------
        # Departments
        # -------------------------------------------------
        cls.production_department = Department.objects.create(
            site=cls.site,
            code="PROD",
            name="Production",
            name_en="Production",
        )

        cls.maintenance_department = Department.objects.create(
            site=cls.site,
            code="MAINT",
            name="Maintenance",
            name_en="Maintenance",
        )

        # -------------------------------------------------
        # Production Supervisor
        # -------------------------------------------------
        cls.production_supervisor = User.objects.create_user(
            username="wo_production_supervisor",
            password="test-password-123",
        )

        UserSiteAccess.objects.create(
            user=cls.production_supervisor,
            site=cls.site,
            is_active=True,
        )

        UserDepartmentAssignment.objects.create(
            user=cls.production_supervisor,
            department=cls.production_department,
            role=UserDepartmentAssignment.Role.SUPERVISOR,
            is_primary=True,
            is_active=True,
        )

        # -------------------------------------------------
        # Production Superintendent
        # -------------------------------------------------
        cls.production_superintendent = User.objects.create_user(
            username="wo_production_superintendent",
            password="test-password-123",
        )

        UserSiteAccess.objects.create(
            user=cls.production_superintendent,
            site=cls.site,
            is_active=True,
        )

        UserDepartmentAssignment.objects.create(
            user=cls.production_superintendent,
            department=cls.production_department,
            role=UserDepartmentAssignment.Role.MANAGER,
            is_primary=True,
            is_active=True,
        )

        # -------------------------------------------------
        # Maintenance Method Planning
        # -------------------------------------------------
        cls.user = User.objects.create_user(
            username="wo_maintenance_method_planning",
            password="test-password-123",
        )

        UserSiteAccess.objects.create(
            user=cls.user,
            site=cls.site,
            is_active=True,
        )

        UserDepartmentAssignment.objects.create(
            user=cls.user,
            department=cls.maintenance_department,
            role=UserDepartmentAssignment.Role.ENGINEER,
            is_primary=True,
            is_active=True,
        )

        # -------------------------------------------------
        # Permissions
        # -------------------------------------------------
        work_request_permissions = Permission.objects.filter(
            content_type__app_label="work_requests",
            content_type__model="workrequest",
            codename__in=[
                "review_workrequest",
                "approve_workrequest",
                "convert_workrequest",
            ],
        )

        cls.production_supervisor.user_permissions.add(
            work_request_permissions.get(
                codename="review_workrequest"
            )
        )

        cls.production_superintendent.user_permissions.add(
            work_request_permissions.get(
                codename="approve_workrequest"
            )
        )

        cls.user.user_permissions.add(
            work_request_permissions.get(
                codename="convert_workrequest"
            )
        )

    def setUp(self):
        self.work_request = create_work_request(
            requested_by=self.production_supervisor,
            site=self.site,
            title="Test pump repair",
            description="Abnormal vibration in centrifugal pump.",
            request_type=WorkRequest.RequestType.CORRECTIVE,
            priority=WorkRequest.Priority.HIGH,
            equipment=self.equipment,
            functional_location=self.functional_location,
        )


    def test_work_order_equipment_must_match_source_request(self):
        with self.assertRaises(ValidationError) as context:
            create_work_order(
                created_by=self.user,
                _allow_source_request=True,
                source_request=self.work_request,
                site=self.site,
                equipment=self.other_equipment,
                functional_location=self.functional_location,
                title="Equipment mismatch test",
                description="Testing equipment consistency.",
                work_type=WorkOrder.WorkType.CORRECTIVE,
                priority=WorkOrder.Priority.HIGH,
            )

        self.assertIn("equipment", context.exception.message_dict)

    def test_work_order_functional_location_must_match_source_request(self):
        with self.assertRaises(ValidationError) as context:
            create_work_order(
                created_by=self.user,
                _allow_source_request=True,
                source_request=self.work_request,
                site=self.site,
                equipment=self.equipment,
                functional_location=self.other_functional_location,
                title="Functional location mismatch test",
                description="Testing functional location consistency.",
                work_type=WorkOrder.WorkType.CORRECTIVE,
                priority=WorkOrder.Priority.HIGH,
            )

        self.assertIn(
            "موقعیت فنی دستور کار باید با موقعیت فنی درخواست مبدأ یکسان باشد.",
            context.exception.messages,
        )


    def approve_request(self):
        change_work_request_status(
            request_id=self.work_request.id,
            new_status=WorkRequest.Status.UNDER_REVIEW,
            actor=self.production_supervisor,
            comment="Review started.",
        )

        change_work_request_status(
            request_id=self.work_request.id,
            new_status=WorkRequest.Status.APPROVED,
            actor=self.production_superintendent,
            comment="Request approved.",
        )

    def test_unapproved_request_cannot_be_converted(self):
        with self.assertRaises(ValidationError):
            convert_work_request_to_work_order(
                request_id=self.work_request.id,
                actor=self.user,
            )

        self.assertEqual(
            WorkOrder.objects.count(),
            0,
        )

    def test_approved_request_is_converted_successfully(self):
        self.approve_request()

        work_order = convert_work_request_to_work_order(
            request_id=self.work_request.id,
            actor=self.user,
        )

        self.work_request.refresh_from_db()

        self.assertEqual(
            work_order.source_request,
            self.work_request,
        )

        self.assertEqual(
            work_order.site,
            self.work_request.site,
        )

        self.assertEqual(
            work_order.title,
            self.work_request.title,
        )

        self.assertEqual(
            work_order.description,
            self.work_request.description,
        )

        self.assertEqual(
            work_order.priority,
            self.work_request.priority,
        )

        self.assertEqual(
            work_order.work_type,
            WorkOrder.WorkType.CORRECTIVE,
        )

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.DRAFT,
        )

        self.assertEqual(
            work_order.created_by,
            self.user,
        )

        self.assertTrue(work_order.work_order_number)

        self.assertEqual(
            self.work_request.status,
            WorkRequest.Status.CONVERTED,
        )

        self.assertEqual(
            WorkOrder.objects.count(),
            1,
        )

        self.assertTrue(
            WorkRequestStatusHistory.objects.filter(
                work_request=self.work_request,
                from_status=WorkRequest.Status.APPROVED,
                to_status=WorkRequest.Status.CONVERTED,
            ).exists()
        )

    def test_request_cannot_be_converted_twice(self):
        self.approve_request()

        convert_work_request_to_work_order(
            request_id=self.work_request.id,
            actor=self.user,
        )

        with self.assertRaises(ValidationError):
            convert_work_request_to_work_order(
                request_id=self.work_request.id,
                actor=self.user,
            )

        self.assertEqual(
            WorkOrder.objects.filter(
                source_request=self.work_request
            ).count(),
            1,
        )

    def test_conversion_requires_actor(self):
        self.approve_request()

        with self.assertRaises(ValidationError):
            convert_work_request_to_work_order(
                request_id=self.work_request.id,
                actor=None,
            )

        self.assertEqual(
            WorkOrder.objects.count(),
            0,
        )

class WorkOrderLifecycleTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.organization = Organization.objects.create(
            code="WO-LIFE-TEST-ORG",
            name="Work Order Lifecycle Test Organization",
        )

        cls.site = Site.objects.create(
            organization=cls.organization,
            code="WO-LIFE-TEST-SITE",
            name="Work Order Lifecycle Test Site",
        )

        cls.user = User.objects.create_user(
            username="wo_lifecycle_test_user",
            password="test-password-123",
        )
        cls.production_department = Department.objects.create(
            site=cls.site,
            code="PROD",
            name="Production",
            name_en="Production",
        )

        cls.maintenance_department = Department.objects.create(
            site=cls.site,
            code="MAINT",
            name="Maintenance",
            name_en="Maintenance",
        )

        cls.production_supervisor = User.objects.create_user(
            username="wo_life_production_supervisor",
            password="test-password-123",
        )

        UserSiteAccess.objects.create(
            user=cls.production_supervisor,
            site=cls.site,
            is_active=True,
        )

        UserDepartmentAssignment.objects.create(
            user=cls.production_supervisor,
            department=cls.production_department,
            role=UserDepartmentAssignment.Role.SUPERVISOR,
            is_primary=True,
            is_active=True,
        )

        cls.production_superintendent = User.objects.create_user(
            username="wo_life_production_superintendent",
            password="test-password-123",
        )

        UserSiteAccess.objects.create(
            user=cls.production_superintendent,
            site=cls.site,
            is_active=True,
        )

        UserDepartmentAssignment.objects.create(
            user=cls.production_superintendent,
            department=cls.production_department,
            role=UserDepartmentAssignment.Role.MANAGER,
            is_primary=True,
            is_active=True,
        )

        cls.user = User.objects.create_user(
            username="wo_life_maintenance_method_planning",
            password="test-password-123",
        )

        UserSiteAccess.objects.create(
            user=cls.user,
            site=cls.site,
            is_active=True,
        )

        UserDepartmentAssignment.objects.create(
            user=cls.user,
            department=cls.maintenance_department,
            role=UserDepartmentAssignment.Role.ENGINEER,
            is_primary=True,
            is_active=True,
        )

        work_request_permissions = Permission.objects.filter(
            content_type__app_label="work_requests",
            content_type__model="workrequest",
            codename__in=[
                "review_workrequest",
                "approve_workrequest",
                "convert_workrequest",
            ],
        )

        cls.production_supervisor.user_permissions.add(
            work_request_permissions.get(
                codename="review_workrequest"
            )
        )

        cls.production_superintendent.user_permissions.add(
            work_request_permissions.get(
                codename="approve_workrequest"
            )
        )

        cls.user.user_permissions.add(
            work_request_permissions.get(
                codename="convert_workrequest"
            )
        )

    def setUp(self):
        self.work_request = create_work_request(
            requested_by=self.production_supervisor,
            site=self.site,
            title="Lifecycle test pump repair",
            description="Testing work order lifecycle.",
            request_type=WorkRequest.RequestType.CORRECTIVE,
            priority=WorkRequest.Priority.HIGH,
        )

        self.approve_request()

        self.work_order = convert_work_request_to_work_order(
            request_id=self.work_request.id,
            actor=self.user,
        )

    def approve_request(self):
        change_work_request_status(
            request_id=self.work_request.id,
            new_status=WorkRequest.Status.UNDER_REVIEW,
            actor=self.production_supervisor,
            comment="Review started.",
        )

        change_work_request_status(
            request_id=self.work_request.id,
            new_status=WorkRequest.Status.APPROVED,
            actor=self.production_superintendent,
            comment="Request approved.",
        )

    

    def test_initial_status_history_is_created(self):
        history = WorkOrderStatusHistory.objects.filter(
            work_order=self.work_order
        )

        self.assertEqual(history.count(), 1)

        first_record = history.first()

        self.assertEqual(first_record.from_status, "")
        self.assertEqual(
            first_record.to_status,
            WorkOrder.Status.DRAFT,
        )

    def test_valid_status_transition(self):
        result = WorkOrderService.change_status(
        self.work_order,
        WorkOrder.Status.PLANNED,
        self.user,
        comment="Planning completed.",
    )

        self.assertEqual(result.status, WorkOrder.Status.PLANNED)

        history = WorkOrderStatusHistory.objects.filter(
            work_order=self.work_order
        ).latest("created_at")

        self.assertEqual(history.from_status, WorkOrder.Status.DRAFT)
        self.assertEqual(history.to_status, WorkOrder.Status.PLANNED)
        self.assertEqual(history.changed_by, self.user)

    def test_invalid_status_transition_is_rejected(self):
        with self.assertRaises(ValidationError):
            WorkOrderService.change_status(
            self.work_order,
            WorkOrder.Status.COMPLETED,
            self.user,
        )

    def test_status_change_requires_actor(self):
        with self.assertRaises(ValidationError):
            change_work_order_status(
            work_order_id=self.work_order.id,
            new_status=WorkOrder.Status.PLANNED,
            actor=None,
        )

    def test_actual_start_is_recorded(self):
        WorkOrderService.change_status(
            self.work_order,
            WorkOrder.Status.PLANNED,
            self.user,
        )

        WorkOrderService.change_status(
            self.work_order,
            WorkOrder.Status.RELEASED,
            self.user,
        )

        result = WorkOrderService.change_status(
            self.work_order,
            WorkOrder.Status.IN_PROGRESS,
            self.user,
        )

        self.assertIsNotNone(result.actual_start)

    
    def test_actual_end_is_recorded(self):
        WorkOrderService.change_status(
            self.work_order,
            WorkOrder.Status.PLANNED,
            self.user,
        )

        WorkOrderService.change_status(
            self.work_order,
            WorkOrder.Status.RELEASED,
            self.user,
        )

        WorkOrderService.change_status(
            self.work_order,
            WorkOrder.Status.IN_PROGRESS,
            self.user,
        )

        result = WorkOrderService.change_status(
            self.work_order,
            WorkOrder.Status.COMPLETED,
            self.user,
            comment="Maintenance completed.",
        )

        self.assertIsNotNone(result.actual_start)
        self.assertIsNotNone(result.actual_end)

    def test_work_order_cannot_be_closed_before_completion(self):
        with self.assertRaises(ValidationError):
            WorkOrderService.change_status(
                self.work_order,
                WorkOrder.Status.CLOSED,
                self.user,
            )


    def test_planned_can_return_to_draft(self):
        work_order = self.create_work_order()

        WorkOrderService.approve(
            work_order,
            self.user,
        )

        WorkOrderService.change_status(
            self.work_order,
            WorkOrder.Status.PLANNED,
            self.user,
        )

        result = WorkOrderService.change_status(
            self.work_order,
            WorkOrder.Status.DRAFT,
            self.user,
        )

        work_order.refresh_from_db()

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.DRAFT,
        )


    def test_released_can_be_put_on_hold(self):
        work_order = self.create_work_order()

        WorkOrderService.approve(
            work_order,
            self.user,
        )

        WorkOrderService.release(
            work_order,
            self.user,
        )

        WorkOrderService.change_status(
            self.work_order,
            WorkOrder.Status.PLANNED,
            self.user,
        )

        WorkOrderService.change_status(
            self.work_order,
            WorkOrder.Status.RELEASED,
            self.user,
        )

        result = WorkOrderService.change_status(
            self.work_order,
            WorkOrder.Status.ON_HOLD,
            self.user,
            comment="Waiting for spare parts.",
        )

        work_order.refresh_from_db()

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.ON_HOLD,
        )

    def test_released_can_be_put_on_hold(self):
        change_work_order_status(
            work_order_id=self.work_order.id,
            new_status=WorkOrder.Status.PLANNED,
            actor=self.user,
        )

        change_work_order_status(
            work_order_id=self.work_order.id,
            new_status=WorkOrder.Status.RELEASED,
            actor=self.user,
        )

        result = change_work_order_status(
            work_order_id=self.work_order.id,
            new_status=WorkOrder.Status.ON_HOLD,
            actor=self.user,
            comment="Waiting for spare parts.",
        )

        self.assertEqual(result.status, WorkOrder.Status.ON_HOLD)

    def test_in_progress_can_be_cancelled(self):
        WorkOrderService.change_status(
            self.work_order,
            WorkOrder.Status.PLANNED,
            self.user,
        )

        WorkOrderService.change_status(
            self.work_order,
            WorkOrder.Status.RELEASED,
            self.user,
        )

        WorkOrderService.change_status(
            self.work_order,
            WorkOrder.Status.IN_PROGRESS,
            self.user,
        )

        result = WorkOrderService.change_status(
            self.work_order,
            WorkOrder.Status.CANCELLED,
            self.user,
            comment="Work order cancelled during execution.",
        )

        self.assertEqual(
            result.status,
            WorkOrder.Status.CANCELLED,
        )

    def test_planned_can_return_to_draft(self):
        change_work_order_status(
            work_order_id=self.work_order.id,
            new_status=WorkOrder.Status.PLANNED,
            actor=self.user,
        )

        result = change_work_order_status(
            work_order_id=self.work_order.id,
            new_status=WorkOrder.Status.DRAFT,
            actor=self.user,
        )

        self.assertEqual(
            result.status,
            WorkOrder.Status.DRAFT,
        )


    def test_released_can_be_put_on_hold(self):
        change_work_order_status(
            work_order_id=self.work_order.id,
            new_status=WorkOrder.Status.PLANNED,
            actor=self.user,
        )

        change_work_order_status(
            work_order_id=self.work_order.id,
            new_status=WorkOrder.Status.RELEASED,
            actor=self.user,
        )

        result = change_work_order_status(
            work_order_id=self.work_order.id,
            new_status=WorkOrder.Status.ON_HOLD,
            actor=self.user,
            comment="Waiting for spare parts.",
        )

        self.assertEqual(
            result.status,
            WorkOrder.Status.ON_HOLD,
        )


    def test_in_progress_can_be_cancelled(self):
        change_work_order_status(
            work_order_id=self.work_order.id,
            new_status=WorkOrder.Status.PLANNED,
            actor=self.user,
        )

        change_work_order_status(
            work_order_id=self.work_order.id,
            new_status=WorkOrder.Status.RELEASED,
            actor=self.user,
        )

        change_work_order_status(
            work_order_id=self.work_order.id,
            new_status=WorkOrder.Status.IN_PROGRESS,
            actor=self.user,
        )

        result = change_work_order_status(
            work_order_id=self.work_order.id,
            new_status=WorkOrder.Status.CANCELLED,
            actor=self.user,
            comment="Work order cancelled during execution.",
        )

        self.assertEqual(
            result.status,
            WorkOrder.Status.CANCELLED,
        )
    


class WorkOrderCreationTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.organization = Organization.objects.create(
            code="WO-CREATE-ORG",
            name="Work Order Creation Organization",
        )

        cls.site = Site.objects.create(
            organization=cls.organization,
            code="WO-CREATE-SITE",
            name="Work Order Creation Site",
        )

        cls.user = User.objects.create_user(
            username="wo_create_test_user",
            password="test-password-123",
        )

    def test_work_order_is_created_successfully(self):
        work_order = create_work_order(
            created_by=self.user,
            site=self.site,
            title="Test direct work order",
            description="Testing direct work order creation.",
            work_type=WorkOrder.WorkType.CORRECTIVE,
            priority=WorkOrder.Priority.HIGH,
        )

        self.assertEqual(work_order.status, WorkOrder.Status.DRAFT)
        self.assertTrue(work_order.work_order_number.startswith("WO-"))

        self.assertEqual(
            WorkOrderStatusHistory.objects.filter(
                work_order=work_order
            ).count(),
            1,
        )

        history = WorkOrderStatusHistory.objects.get(
            work_order=work_order
        )

        self.assertEqual(history.from_status, "")
        self.assertEqual(history.to_status, WorkOrder.Status.DRAFT)
        self.assertEqual(history.changed_by, self.user)

    def test_creation_requires_actor(self):
        with self.assertRaises(ValidationError):
            create_work_order(
                created_by=None,
                site=self.site,
                title="Invalid work order",
                work_type=WorkOrder.WorkType.CORRECTIVE,
                priority=WorkOrder.Priority.NORMAL,
            )

        self.assertEqual(WorkOrder.objects.count(), 0)

    def test_new_work_order_cannot_start_with_other_status(self):
        with self.assertRaises(ValidationError):
            create_work_order(
                created_by=self.user,
                site=self.site,
                title="Invalid initial status",
                work_type=WorkOrder.WorkType.CORRECTIVE,
                priority=WorkOrder.Priority.NORMAL,
                status=WorkOrder.Status.PLANNED,
            )

        self.assertEqual(WorkOrder.objects.count(), 0)

    
