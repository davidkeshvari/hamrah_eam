from django.contrib.auth import get_user_model
from django.test import TestCase

from organization.models import Organization, Site
from work_requests.models import WorkRequest
from work_orders.models import WorkOrder
from work_management.services import WorkOrderService


User = get_user_model()


class RequestToWorkOrderTypeMappingTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="mapping_user",
        )

        self.organization = Organization.objects.create(
            code="MAP-ORG",
            name="Mapping Organization",
        )

        self.site = Site.objects.create(
            organization=self.organization,
            code="MAP-SITE",
            name="Mapping Site",
        )

    def create_request(self, request_type):
        return WorkRequest.objects.create(
            site=self.site,
            requested_by=self.user,
            title=f"Request {request_type}",
            description="Request type mapping test",
            request_type=request_type,
            priority=WorkRequest.Priority.NORMAL,
            status=WorkRequest.Status.APPROVED,
        )

    def test_corrective_maps_to_corrective(self):
        request = self.create_request(
            WorkRequest.RequestType.CORRECTIVE,
        )

        work_order = WorkOrderService.create_from_request(
            request,
            self.user,
        )

        self.assertEqual(
            work_order.work_type,
            WorkOrder.WorkType.CORRECTIVE,
        )

    def test_inspection_maps_to_other_under_current_implementation(self):
        request = self.create_request(
            WorkRequest.RequestType.INSPECTION,
        )

        work_order = WorkOrderService.create_from_request(
            request,
            self.user,
        )

        self.assertEqual(
            work_order.work_type,
            WorkOrder.WorkType.INSPECTION,
        )

    def test_improvement_maps_to_other_under_current_implementation(self):
        request = self.create_request(
            WorkRequest.RequestType.IMPROVEMENT,
        )

        work_order = WorkOrderService.create_from_request(
            request,
            self.user,
        )

        self.assertEqual(
            work_order.work_type,
            WorkOrder.WorkType.IMPROVEMENT,
        )

    def test_safety_maps_to_other_under_current_implementation(self):
        request = self.create_request(
            WorkRequest.RequestType.SAFETY,
        )

        work_order = WorkOrderService.create_from_request(
            request,
            self.user,
        )

        self.assertEqual(
            work_order.work_type,
            WorkOrder.WorkType.OTHER,
        )

    def test_other_maps_to_other(self):
        request = self.create_request(
            WorkRequest.RequestType.OTHER,
        )

        work_order = WorkOrderService.create_from_request(
            request,
            self.user,
        )

        self.assertEqual(
            work_order.work_type,
            WorkOrder.WorkType.OTHER,
        )