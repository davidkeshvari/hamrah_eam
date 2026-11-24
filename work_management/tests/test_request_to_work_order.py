from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase

from organization.models import Organization, Site
from work_management.services import (
    WorkManagementService,
    WorkRequestService,
    WorkOrderService,
)
from work_requests.models import WorkRequest, WorkRequestStatusHistory
from work_orders.models import WorkOrder, WorkOrderStatusHistory

User = get_user_model()


class RequestToWorkOrderIntegrationTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="request_to_wo_test_user",
        )

        self.organization = Organization.objects.create(
            code="RWO-TEST-ORG",
            name="Request To Work Order Test Organization",
        )

        self.site = Site.objects.create(
            organization=self.organization,
            code="RWO-TEST-SITE",
            name="Request To Work Order Test Site",
        )

    def create_request(self):
        return WorkRequest.objects.create(
            site=self.site,
            requested_by=self.user,
            title="Request To Work Order Integration Test",
            description="Integration test for request to work order conversion.",
            request_type=WorkRequest.RequestType.CORRECTIVE,
            priority=WorkRequest.Priority.NORMAL,
            status=WorkRequest.Status.NEW,
        )

    def submit_and_approve(self, request):
        WorkRequestService.submit(
            request,
            self.user,
            comment="Submitted for integration test",
        )

        request.refresh_from_db()

        self.assertEqual(
            request.status,
            WorkRequest.Status.UNDER_REVIEW,
        )

        WorkRequestService.approve(
            request,
            self.user,
            comment="Approved for work order creation",
        )

        request.refresh_from_db()

        self.assertEqual(
            request.status,
            WorkRequest.Status.APPROVED,
        )

        return request

    def test_request_can_be_submitted_approved_and_converted_to_work_order(self):
        request = self.create_request()

        self.submit_and_approve(request)

        work_order = WorkManagementService.convert_request_to_work_order(
            request_id=request.id,
            actor=self.user,
        )

        request.refresh_from_db()
        work_order.refresh_from_db()

        self.assertEqual(
            request.status,
            WorkRequest.Status.CONVERTED,
        )

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.DRAFT,
        )

        self.assertEqual(
            work_order.source_request_id,
            request.id,
        )

        self.assertEqual(
            work_order.site_id,
            request.site_id,
        )

        self.assertEqual(
            work_order.title,
            request.title,
        )

        self.assertEqual(
            work_order.description,
            request.description,
        )

        self.assertEqual(
            work_order.priority,
            request.priority,
        )

    def test_convert_request_requires_approved_request(self):
        request = self.create_request()

        with self.assertRaises(ValidationError):
            WorkManagementService.convert_request_to_work_order(
                request_id=request.id,
                actor=self.user,
            )

        request.refresh_from_db()

        self.assertEqual(
            request.status,
            WorkRequest.Status.NEW,
        )

        self.assertEqual(
            WorkOrder.objects.count(),
            0,
        )

    def test_submit_then_approve_changes_request_status_correctly(self):
        request = self.create_request()

        WorkRequestService.submit(
            request,
            self.user,
            comment="Submit integration test",
        )

        request.refresh_from_db()

        self.assertEqual(
            request.status,
            WorkRequest.Status.UNDER_REVIEW,
        )

        WorkRequestService.approve(
            request,
            self.user,
            comment="Approve integration test",
        )

        request.refresh_from_db()

        self.assertEqual(
            request.status,
            WorkRequest.Status.APPROVED,
        )

        self.assertEqual(
            request.reviewed_by_id,
            self.user.id,
        )

    def test_create_from_request_creates_draft_work_order(self):
        request = self.create_request()

        self.submit_and_approve(request)

        work_order = WorkOrderService.create_from_request(
            request,
            self.user,
        )

        work_order.refresh_from_db()

        self.assertEqual(
            work_order.status,
            WorkOrder.Status.DRAFT,
        )

        self.assertEqual(
            work_order.source_request_id,
            request.id,
        )

        self.assertEqual(
            work_order.site_id,
            request.site_id,
        )

        self.assertEqual(
            work_order.title,
            request.title,
        )

        self.assertEqual(
            work_order.description,
            request.description,
        )

    def test_conversion_does_not_create_duplicate_work_order(self):
        request = self.create_request()

        self.submit_and_approve(request)

        first_work_order = (
            WorkManagementService.convert_request_to_work_order(
                request_id=request.id,
                actor=self.user,
            )
        )

        self.assertEqual(
            WorkOrder.objects.count(),
            1,
        )

        request.refresh_from_db()

        self.assertEqual(
            request.status,
            WorkRequest.Status.CONVERTED,
        )

        with self.assertRaises(ValidationError):
            WorkManagementService.convert_request_to_work_order(
                request_id=request.id,
                actor=self.user,
            )

        self.assertEqual(
            WorkOrder.objects.count(),
            1,
        )

        existing_work_order = WorkOrder.objects.get(
            source_request=request,
        )

        self.assertEqual(
            existing_work_order.id,
            first_work_order.id,
        )

    @patch(
        "work_management.services.WorkOrderService.create_from_request"
    )
    def test_conversion_rolls_back_when_work_order_creation_fails(
        self,
        mock_create_from_request,
    ):
        request = self.create_request()

        self.submit_and_approve(request)

        mock_create_from_request.side_effect = RuntimeError(
            "Simulated work order creation failure"
        )

        with self.assertRaises(RuntimeError):
            WorkManagementService.convert_request_to_work_order(
                request_id=request.id,
                actor=self.user,
            )

        request.refresh_from_db()

        self.assertEqual(
            request.status,
            WorkRequest.Status.APPROVED,
        )

        self.assertEqual(
            WorkOrder.objects.count(),
            0,
        )

    @patch(
            "work_management.services.WorkOrderService.create_from_request"
        )
    def test_convert_request_delegates_to_work_order_service(
            self,
            mock_create_from_request,
        ):
            request = self.create_request()

            self.submit_and_approve(request)

            mock_work_order = object()
            mock_create_from_request.return_value = mock_work_order

            result = WorkManagementService.convert_request_to_work_order(
                request_id=request.id,
                actor=self.user,
            )

            self.assertIs(
                result,
                mock_work_order,
            )

            mock_create_from_request.assert_called_once()

            called_request = mock_create_from_request.call_args.args[0]
            called_actor = mock_create_from_request.call_args.args[1]

            self.assertEqual(
                called_request.id,
                request.id,
            )

            self.assertEqual(
                called_actor.id,
                self.user.id,
            )    

    def test_conversion_creates_request_status_history(self):
        request = self.create_request()

        self.submit_and_approve(request)

        WorkManagementService.convert_request_to_work_order(
            request_id=request.id,
            actor=self.user,
        )

        history = WorkRequestStatusHistory.objects.filter(
            work_request=request,
        )

        self.assertEqual(
            history.count(),
            3,
        )

        self.assertTrue(
            history.filter(
                from_status=WorkRequest.Status.NEW,
                to_status=WorkRequest.Status.UNDER_REVIEW,
            ).exists()
        )

        self.assertTrue(
            history.filter(
                from_status=WorkRequest.Status.UNDER_REVIEW,
                to_status=WorkRequest.Status.APPROVED,
            ).exists()
        )

        self.assertTrue(
            history.filter(
                from_status=WorkRequest.Status.APPROVED,
                to_status=WorkRequest.Status.CONVERTED,
            ).exists()
        )

        conversion_history = history.filter(
            from_status=WorkRequest.Status.APPROVED,
            to_status=WorkRequest.Status.CONVERTED,
        ).get()

        self.assertEqual(
            conversion_history.changed_by_id,
            self.user.id,
        )

    def test_conversion_creates_work_order_status_history(self):
        request = self.create_request()

        self.submit_and_approve(request)

        work_order = (
            WorkManagementService.convert_request_to_work_order(
                request_id=request.id,
                actor=self.user,
            )
        )

        history = WorkOrderStatusHistory.objects.filter(
            work_order=work_order,
        ).order_by("id")

        self.assertEqual(history.count(), 1)

        self.assertEqual(
            history[0].from_status,
            "",
        )

        self.assertEqual(
            history[0].to_status,
            WorkOrder.Status.DRAFT,
        )

        self.assertEqual(
            history[0].changed_by_id,
            self.user.id,
        )

    def test_conversion_copies_equipment_and_functional_location(self):
        request = self.create_request()

        self.submit_and_approve(request)

        work_order = (
            WorkManagementService.convert_request_to_work_order(
                request_id=request.id,
                actor=self.user,
            )
        )

        self.assertEqual(
            work_order.equipment_id,
            request.equipment_id,
        )

        self.assertEqual(
            work_order.functional_location_id,
            request.functional_location_id,
        )

    def test_corrective_request_creates_corrective_work_order(self):
        request = self.create_request()

        self.assertEqual(
            request.request_type,
            WorkRequest.RequestType.CORRECTIVE,
        )

        self.submit_and_approve(request)

        work_order = (
            WorkManagementService.convert_request_to_work_order(
                request_id=request.id,
                actor=self.user,
            )
        )

        self.assertEqual(
            work_order.work_type,
            WorkOrder.WorkType.CORRECTIVE,
        )

    def test_inspection_request_creates_inspection_work_order(self):
        request = self.create_request()

        request.request_type = WorkRequest.RequestType.INSPECTION
        request.save(update_fields=["request_type"])

        self.submit_and_approve(request)

        work_order = (
            WorkManagementService.convert_request_to_work_order(
                request_id=request.id,
                actor=self.user,
            )
        )

        self.assertEqual(
            work_order.work_type,
            WorkOrder.WorkType.INSPECTION,
        )    

    @patch(
            "work_management.services.WorkOrder.save",
            side_effect=RuntimeError(
                "Simulated WorkOrder save failure"
            ),
    )
    def test_conversion_rolls_back_when_work_order_save_fails(
        self,
        mock_work_order_save,
    ):
        request = self.create_request()

        self.submit_and_approve(request)

        with self.assertRaises(RuntimeError):
            WorkManagementService.convert_request_to_work_order(
                request_id=request.id,
                actor=self.user,
            )

        request.refresh_from_db()

        self.assertEqual(
            request.status,
            WorkRequest.Status.APPROVED,
        )

        self.assertEqual(
            WorkOrder.objects.count(),
            0,
        )

        self.assertEqual(
            WorkRequestStatusHistory.objects.filter(
                work_request=request,
            ).count(),
            2,
        )

        self.assertEqual(
            WorkOrderStatusHistory.objects.count(),
            0,
        )

    
    def test_conversion_rolls_back_when_request_save_fails(self):
        request = self.create_request()

        self.submit_and_approve(request)

        with patch(
            "work_management.services.WorkRequest.save",
            side_effect=RuntimeError(
                "Simulated WorkRequest save failure"
            ),
        ):
            with self.assertRaises(RuntimeError):
                WorkManagementService.convert_request_to_work_order(
                    request_id=request.id,
                    actor=self.user,
                )

        request.refresh_from_db()

        self.assertEqual(
            request.status,
            WorkRequest.Status.APPROVED,
        )

        self.assertEqual(
            WorkOrder.objects.count(),
            0,
        )

        self.assertEqual(
            WorkRequestStatusHistory.objects.filter(
                work_request=request,
            ).count(),
            2,
        )

        self.assertEqual(
            WorkOrderStatusHistory.objects.count(),
            0,
        )

   
    def test_conversion_rolls_back_when_request_history_creation_fails(self):
        request = self.create_request()

        self.submit_and_approve(request)

        original_create = (
            WorkRequestStatusHistory.objects.create
        )

        def fail_on_conversion_history(*args, **kwargs):
            if (
                kwargs.get("to_status")
                == WorkRequest.Status.CONVERTED
            ):
                raise RuntimeError(
                    "Simulated request history failure"
                )

            return original_create(*args, **kwargs)

        with patch(
            "work_management.services.WorkRequestStatusHistory.objects.create",
            side_effect=fail_on_conversion_history,
        ):
            with self.assertRaises(RuntimeError):
                WorkManagementService.convert_request_to_work_order(
                    request_id=request.id,
                    actor=self.user,
                )

        request.refresh_from_db()

        self.assertEqual(
            request.status,
            WorkRequest.Status.APPROVED,
        )

        self.assertEqual(
            WorkOrder.objects.count(),
            0,
        )

        self.assertEqual(
            WorkRequestStatusHistory.objects.filter(
                work_request=request,
            ).count(),
            2,
        )

        self.assertEqual(
            WorkOrderStatusHistory.objects.count(),
            0,
        )

    @patch(
        "work_management.services.WorkOrderStatusHistory.objects.create",
        side_effect=RuntimeError(
            "Simulated work order history failure"
        ),
    )
    def test_conversion_rolls_back_when_work_order_history_creation_fails(
        self,
        mock_history_create,
    ):
        request = self.create_request()

        self.submit_and_approve(request)

        with self.assertRaises(RuntimeError):
            WorkManagementService.convert_request_to_work_order(
                request_id=request.id,
                actor=self.user,
            )

        request.refresh_from_db()

        self.assertEqual(
            request.status,
            WorkRequest.Status.APPROVED,
        )

        self.assertEqual(
            WorkOrder.objects.count(),
            0,
        )

        self.assertEqual(
            WorkRequestStatusHistory.objects.filter(
                work_request=request,
            ).count(),
            2,
        )

        self.assertEqual(
            WorkOrderStatusHistory.objects.count(),
            0,
        )    