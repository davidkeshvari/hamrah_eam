from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase

from organization.models import Organization, Site
from work_management.services import WorkRequestService
from work_requests.models import (
    WorkRequest,
    WorkRequestStatusHistory,
)


User = get_user_model()


class WorkRequestLifecycleTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="request_lifecycle_user",
        )

        self.reviewer = User.objects.create_user(
            username="request_reviewer",
        )

        self.organization = Organization.objects.create(
            code="REQ-LIFE-ORG",
            name="Request Lifecycle Organization",
        )

        self.site = Site.objects.create(
            organization=self.organization,
            code="REQ-LIFE-SITE",
            name="Request Lifecycle Site",
        )

    def create_request(
        self,
        status=WorkRequest.Status.NEW,
    ):
        return WorkRequest.objects.create(
            site=self.site,
            requested_by=self.user,
            title="Lifecycle Test Request",
            description="Request lifecycle test",
            request_type=WorkRequest.RequestType.CORRECTIVE,
            priority=WorkRequest.Priority.NORMAL,
            status=status,
        )

    def test_new_request_can_be_submitted(self):
        request = self.create_request()

        WorkRequestService.submit(
            request,
            self.user,
        )

        request.refresh_from_db()

        self.assertEqual(
            request.status,
            WorkRequest.Status.UNDER_REVIEW,
        )

    def test_submit_creates_history(self):
        request = self.create_request()

        WorkRequestService.submit(
            request,
            self.user,
            comment="Submitted",
        )

        histories = WorkRequestStatusHistory.objects.filter(
            work_request=request,
        )

        self.assertEqual(histories.count(), 1)

        history = histories.first()

        self.assertEqual(
            history.from_status,
            WorkRequest.Status.NEW,
        )

        self.assertEqual(
            history.to_status,
            WorkRequest.Status.UNDER_REVIEW,
        )

        self.assertEqual(
            history.changed_by,
            self.user,
        )

        self.assertEqual(
            history.comment,
            "Submitted",
        )

    def test_under_review_request_can_be_approved(self):
        request = self.create_request(
            status=WorkRequest.Status.UNDER_REVIEW,
        )

        WorkRequestService.approve(
            request,
            self.reviewer,
            comment="Approved",
        )

        request.refresh_from_db()

        self.assertEqual(
            request.status,
            WorkRequest.Status.APPROVED,
        )

        self.assertEqual(
            request.reviewed_by,
            self.reviewer,
        )

        self.assertIsNotNone(
            request.reviewed_at,
        )

    def test_approve_creates_history(self):
        request = self.create_request(
            status=WorkRequest.Status.UNDER_REVIEW,
        )

        WorkRequestService.approve(
            request,
            self.reviewer,
            comment="Approved",
        )

        histories = WorkRequestStatusHistory.objects.filter(
            work_request=request,
        )

        self.assertEqual(histories.count(), 1)

        history = histories.first()

        self.assertEqual(
            history.from_status,
            WorkRequest.Status.UNDER_REVIEW,
        )

        self.assertEqual(
            history.to_status,
            WorkRequest.Status.APPROVED,
        )

        self.assertEqual(
            history.changed_by,
            self.reviewer,
        )

    def test_submit_cannot_be_called_from_approved(self):
        request = self.create_request(
            status=WorkRequest.Status.APPROVED,
        )

        with self.assertRaises(ValidationError):
            WorkRequestService.submit(
                request,
                self.user,
            )

    def test_approve_cannot_be_called_from_new(self):
        request = self.create_request()

        with self.assertRaises(ValidationError):
            WorkRequestService.approve(
                request,
                self.reviewer,
            )

    def test_approve_rollback_when_history_creation_fails(self):
        request = self.create_request(
            status=WorkRequest.Status.UNDER_REVIEW,
        )

        with patch(
            "work_management.services.WorkRequestStatusHistory.objects.create",
            side_effect=RuntimeError("history failure"),
        ):
            with self.assertRaises(RuntimeError):
                WorkRequestService.approve(
                    request,
                    self.reviewer,
                )

        request.refresh_from_db()

        self.assertEqual(
            request.status,
            WorkRequest.Status.UNDER_REVIEW,
        )

        self.assertIsNone(
            request.reviewed_by,
        )

        self.assertIsNone(
            request.reviewed_at,
        )

        self.assertEqual(
            WorkRequestStatusHistory.objects.filter(
                work_request=request,
            ).count(),
            0,
        )

    def test_submit_rollback_when_history_creation_fails(self):
        request = self.create_request()

        with patch(
            "work_management.services.WorkRequestStatusHistory.objects.create",
            side_effect=RuntimeError("history failure"),
        ):
            with self.assertRaises(RuntimeError):
                WorkRequestService.submit(
                    request,
                    self.user,
                )

        request.refresh_from_db()

        self.assertEqual(
            request.status,
            WorkRequest.Status.NEW,
        )

        self.assertIsNone(
            request.reviewed_by,
        )

        self.assertIsNone(
            request.reviewed_at,
        )

        self.assertEqual(
            WorkRequestStatusHistory.objects.filter(
                work_request=request,
            ).count(),
            0,
        )

    def test_status_history_preserves_full_submit_approve_sequence(self):
        request = self.create_request()

        WorkRequestService.submit(
            request,
            self.user,
            comment="Submit",
        )

        WorkRequestService.approve(
            request,
            self.reviewer,
            comment="Approve",
        )

        histories = (
            WorkRequestStatusHistory.objects
            .filter(work_request=request)
            .order_by("created_at")
        )

        self.assertEqual(histories.count(), 2)

        self.assertEqual(
            histories[0].from_status,
            WorkRequest.Status.NEW,
        )

        self.assertEqual(
            histories[0].to_status,
            WorkRequest.Status.UNDER_REVIEW,
        )

        self.assertEqual(
            histories[1].from_status,
            WorkRequest.Status.UNDER_REVIEW,
        )

        self.assertEqual(
            histories[1].to_status,
            WorkRequest.Status.APPROVED,
        )