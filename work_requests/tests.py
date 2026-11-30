
from django.test import TestCase
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import PermissionDenied
from assets.models import (
    FunctionalLocation,
    EquipmentClass,
    EquipmentType,
    Equipment,
)
from .models import WorkRequest
from .models import WorkRequestStatusHistory

User = get_user_model()
from work_requests.services import (
    change_work_request_status,
    self_approve_work_request,
)
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from organization.models import Organization, Site, Department
from identity.models import UserDepartmentAssignment
from .services import (
    change_work_request_status,
    create_work_request,
)

class WorkRequestValidationTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.organization = Organization.objects.create(
            code="ORG-TEST",
            name="Test Organization",
        )

        cls.site1 = Site.objects.create(
            organization=cls.organization,
            code="SITE-01",
            name="Test Site 1",
        )

        cls.site2 = Site.objects.create(
            organization=cls.organization,
            code="SITE-02",
            name="Test Site 2",
        )

        cls.floc = FunctionalLocation.objects.create(
            site=cls.site1,
            code="AREA-01",
            name="Test Area",
        )

        cls.equipment_class = EquipmentClass.objects.create(
            code="PUMP-TEST",
            name="Pump",
        )

        cls.equipment_type = EquipmentType.objects.create(
            equipment_class=cls.equipment_class,
            code="CENT-TEST",
            name="Centrifugal Pump",
        )

        cls.equipment = Equipment.objects.create(
            site=cls.site1,
            functional_location=cls.floc,
            equipment_type=cls.equipment_type,
            tag_number="PUMP-TEST-001",
            name="Test Pump",
        )

        cls.user = User.objects.create_user(
            username="wr_test_user",
            password="test-password-123",
        )

    def create_request(self, **kwargs):
        data = {
            "site": self.site1,
            "equipment": self.equipment,
            "functional_location": self.floc,
            "requested_by": self.user,
            "title": "Test Work Request",
            "description": "Test description",
            "request_type": "CORRECTIVE",
            "priority": "NORMAL",
        }

        data.update(kwargs)

        return WorkRequest(**data)

    def test_valid_work_request(self):
        request = self.create_request()
        request.full_clean()
        request.save()

        self.assertEqual(
            WorkRequest.objects.count(),
            1,
        )

    def test_equipment_from_another_site_is_rejected(self):
        request = self.create_request(site=self.site2)

        with self.assertRaises(ValidationError):
            request.full_clean()

    def test_functional_location_from_another_site_is_rejected(self):
        request = self.create_request(
            site=self.site2,
            equipment=None,
        )

        with self.assertRaises(ValidationError):
            request.full_clean()

    def test_empty_title_is_rejected(self):
        request = self.create_request(title="")

        with self.assertRaises(ValidationError):
            request.full_clean()

    def test_default_status_is_new(self):
        request = self.create_request()

        self.assertEqual(
            request.status,
            WorkRequest.Status.NEW,
        )

from work_requests.services import (
    change_work_request_status,
    create_work_request,
)

class WorkRequestStatusServiceTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.organization = Organization.objects.create(
            code="ORG-STATUS",
            name="Status Test Organization",
        )

        cls.site = Site.objects.create(
            organization=cls.organization,
            code="SITE-STATUS",
            name="Status Test Site",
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

        # -------------------------------------------------
        # Production Supervisor
        # -------------------------------------------------
        cls.production_supervisor = User.objects.create_user(
            username="production_supervisor",
            password="test-password-123",
        )

        cls._assign_site(
            cls.production_supervisor,
            cls.site,
        )

        cls._assign_department(
            cls.production_supervisor,
            cls.production_department,
            UserDepartmentAssignment.Role.SUPERVISOR,
        )

        cls._grant_permissions(
            cls.production_supervisor,
            "review_workrequest",
        )

        # -------------------------------------------------
        # Production Superintendent
        # -------------------------------------------------
        cls.production_superintendent = User.objects.create_user(
            username="production_superintendent",
            password="test-password-123",
        )

        cls._assign_site(
            cls.production_superintendent,
            cls.site,
        )

        cls._assign_department(
            cls.production_superintendent,
            cls.production_department,
            UserDepartmentAssignment.Role.MANAGER,
        )

        cls._grant_permissions(
            cls.production_superintendent,
            "approve_workrequest",
            "return_workrequest",
            "reject_workrequest",
        )

        # -------------------------------------------------
        # Maintenance Method Planning
        # -------------------------------------------------
        cls.maintenance_method_planning = User.objects.create_user(
            username="maintenance_method_planning",
            password="test-password-123",
        )

        cls._assign_site(
            cls.maintenance_method_planning,
            cls.site,
        )

        cls._assign_department(
            cls.maintenance_method_planning,
            cls.maintenance_department,
            UserDepartmentAssignment.Role.ENGINEER,
        )

        cls._grant_permissions(
            cls.maintenance_method_planning,
            "convert_workrequest",
        )

        # -------------------------------------------------
        # Generic user
        # -------------------------------------------------
        cls.user = User.objects.create_user(
            username="status_test_user",
            password="test-password-123",
        )

    @classmethod
    def _assign_site(cls, user, site):
        from identity.models import UserSiteAccess

        UserSiteAccess.objects.create(
            user=user,
            site=site,
            is_active=True,
        )

    @classmethod
    def _assign_department(cls, user, department, role):
        UserDepartmentAssignment.objects.create(
            user=user,
            department=department,
            role=role,
            is_primary=True,
            is_active=True,
        )

    @classmethod
    def _grant_permissions(cls, user, *codenames):
        content_type = (
            Permission.objects
            .get(codename="view_workrequest")
            .content_type
        )

        permissions = Permission.objects.filter(
            content_type=content_type,
            codename__in=codenames,
        )

        user.user_permissions.add(*permissions)

    def setUp(self):
        self.work_request = WorkRequest.objects.create(
            site=self.site,
            requested_by=self.production_supervisor,
            title="Status Test Request",
            description="Testing status workflow.",
        )

    def test_new_to_under_review(self):
        change_work_request_status(
            request_id=self.work_request.id,
            new_status=WorkRequest.Status.UNDER_REVIEW,
            actor=self.production_supervisor,
            comment="Started review.",
        )

        self.work_request.refresh_from_db()

        self.assertEqual(
            self.work_request.status,
            WorkRequest.Status.UNDER_REVIEW,
        )

        self.assertEqual(
            self.work_request.status_history.count(),
            1,
        )

    def test_approval_requires_review_state(self):
        with self.assertRaises(ValidationError):
            change_work_request_status(
                request_id=self.work_request.id,
                new_status=WorkRequest.Status.APPROVED,
                actor=self.production_superintendent,
            )

    def test_rejection_requires_comment(self):
        change_work_request_status(
            request_id=self.work_request.id,
            new_status=WorkRequest.Status.UNDER_REVIEW,
            actor=self.production_supervisor,
        )

        with self.assertRaises(ValidationError):
            change_work_request_status(
                request_id=self.work_request.id,
                new_status=WorkRequest.Status.REJECTED,
                actor=self.production_superintendent,
                comment="",
            )

    def test_rejection_with_comment(self):
        change_work_request_status(
            request_id=self.work_request.id,
            new_status=WorkRequest.Status.UNDER_REVIEW,
            actor=self.production_supervisor,
        )

        change_work_request_status(
            request_id=self.work_request.id,
            new_status=WorkRequest.Status.REJECTED,
            actor=self.production_superintendent,
            comment="Duplicate request.",
        )

        self.work_request.refresh_from_db()

        self.assertEqual(
            self.work_request.status,
            WorkRequest.Status.REJECTED,
        )

        self.assertEqual(
            self.work_request.rejection_reason,
            "Duplicate request.",
        )

        self.assertEqual(
            self.work_request.status_history.count(),
            2,
        )

    def test_invalid_transition_is_rejected(self):
        with self.assertRaises(ValidationError):
            change_work_request_status(
                request_id=self.work_request.id,
                new_status=WorkRequest.Status.CONVERTED,
                actor=self.production_supervisor,
            )

    def test_returned_can_go_back_to_under_review(self):
        # Production Supervisor submits
        change_work_request_status(
            request_id=self.work_request.id,
            new_status=WorkRequest.Status.UNDER_REVIEW,
            actor=self.production_supervisor,
        )

        # Production Superintendent returns
        change_work_request_status(
            request_id=self.work_request.id,
            new_status=WorkRequest.Status.RETURNED,
            actor=self.production_superintendent,
            comment="اصلاح اطلاعات درخواست",
        )

        # Production Supervisor resubmits
        change_work_request_status(
            request_id=self.work_request.id,
            new_status=WorkRequest.Status.UNDER_REVIEW,
            actor=self.production_supervisor,
            comment="اطلاعات اصلاح شد.",
        )

        self.work_request.refresh_from_db()

        self.assertEqual(
            self.work_request.status,
            WorkRequest.Status.UNDER_REVIEW,
        )

        self.assertEqual(
            self.work_request.status_history.count(),
            3,
        )

    def test_under_review_to_approved(self):
        change_work_request_status(
            request_id=self.work_request.id,
            new_status=WorkRequest.Status.UNDER_REVIEW,
            actor=self.production_supervisor,
        )

        change_work_request_status(
            request_id=self.work_request.id,
            new_status=WorkRequest.Status.APPROVED,
            actor=self.production_superintendent,
            comment="تأیید درخواست",
        )

        self.work_request.refresh_from_db()

        self.assertEqual(
            self.work_request.status,
            WorkRequest.Status.APPROVED,
        )

        self.assertEqual(
            self.work_request.status_history.count(),
            2,
        )

    def test_approved_can_be_converted(self):
        change_work_request_status(
            request_id=self.work_request.id,
            new_status=WorkRequest.Status.UNDER_REVIEW,
            actor=self.production_supervisor,
        )

        change_work_request_status(
            request_id=self.work_request.id,
            new_status=WorkRequest.Status.APPROVED,
            actor=self.production_superintendent,
            comment="تأیید درخواست",
        )

        change_work_request_status(
            request_id=self.work_request.id,
            new_status=WorkRequest.Status.CONVERTED,
            actor=self.maintenance_method_planning,
            comment="تبدیل به دستور کار",
        )

        self.work_request.refresh_from_db()

        self.assertEqual(
            self.work_request.status,
            WorkRequest.Status.CONVERTED,
        )

        self.assertEqual(
            self.work_request.status_history.count(),
            3,
        )


class WorkRequestNumberingTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.organization = Organization.objects.create(
            code="ORG-NUMBER",
            name="Numbering Test Organization",
        )

        cls.site = Site.objects.create(
            organization=cls.organization,
            code="SITE-NUMBER",
            name="Numbering Test Site",
        )

        cls.user = User.objects.create_user(
            username="numbering_test_user",
            password="test-password-123",
        )

    def create_request(self, title):
        return WorkRequest.objects.create(
            site=self.site,
            requested_by=self.user,
            title=title,
            description="Numbering test.",
        )

    def test_request_number_is_generated_automatically(self):
        request = self.create_request("First Numbered Request")

        self.assertIsNotNone(request.request_number)

        self.assertRegex(
            request.request_number,
            r"^WR-\d{4}-\d{6}$",
        )

    def test_request_numbers_are_sequential_and_unique(self):
        request1 = self.create_request("First Request")
        request2 = self.create_request("Second Request")

        self.assertNotEqual(
            request1.request_number,
            request2.request_number,
        )

        self.assertEqual(
            int(request2.request_number[-6:]),
            int(request1.request_number[-6:]) + 1,
        )
class WorkRequestCreationServiceTests(TestCase):

    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="wr_creator",
            password="test123",
        )

        self.organization = Organization.objects.create(
            code="WR-ORG",
            name="Work Request Organization",
        )

        self.site = Site.objects.create(
            organization=self.organization,
            code="WR-SITE",
            name="Work Request Site",
        )

    def test_create_work_request_creates_initial_history(self):
        work_request = create_work_request(
            requested_by=self.user,
            site=self.site,
            title="Test pump request",
            description="Testing request creation service",
            request_type=WorkRequest.RequestType.CORRECTIVE,
            priority=WorkRequest.Priority.NORMAL,
        )

        self.assertEqual(
            work_request.status,
            WorkRequest.Status.NEW,
        )

        self.assertTrue(work_request.request_number)

        history = WorkRequestStatusHistory.objects.get(
            work_request=work_request,
        )

        self.assertEqual(history.from_status, "")
        self.assertEqual(
            history.to_status,
            WorkRequest.Status.NEW,
        )
        self.assertEqual(history.changed_by, self.user)

    def test_create_work_request_rolls_back_on_invalid_data(self):
        initial_count = WorkRequest.objects.count()

        with self.assertRaises(ValidationError):
            create_work_request(
                requested_by=self.user,
                site=self.site,
                title="",
                description="Invalid request",
            )

        self.assertEqual(
            WorkRequest.objects.count(),
            initial_count,
        )        