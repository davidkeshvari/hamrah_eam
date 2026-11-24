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


class WorkRequestRejectReturnTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="reject_return_user",
        )

        self.reviewer = User.objects.create_user(
            username="reject_return_reviewer",
        )

        self.organization = Organization.objects.create(
            code="REQ-RR-ORG",
            name="Request Reject Return Organization",
        )

        self.site = Site.objects.create(
            organization=self.organization,
            code="REQ-RR-SITE",
            name="Request Reject Return Site",
        )

    def create_request(
        self,
        status=WorkRequest.Status.UNDER_REVIEW,
    ):
        return WorkRequest.objects.create(
            site=self.site,
            requested_by=self.user,
            title="Reject Return Test Request",
            description="Reject return lifecycle test",
            request_type=WorkRequest.RequestType.CORRECTIVE,
            priority=WorkRequest.Priority.NORMAL,
            status=status,
        )

    def test_under_review_request_can_be_rejected(self):
        request = self.create_request()

        WorkRequestService.reject(
            request,
            self.reviewer,
            "شرایط فنی مناسب نیست.",
        )

        request.refresh_from_db()

        self.assertEqual(
            request.status,
            WorkRequest.Status.REJECTED,
        )

        self.assertEqual(
            request.reviewed_by,
            self.reviewer,
        )

        self.assertIsNotNone(
            request.reviewed_at,
        )

        self.assertEqual(
            request.rejection_reason,
            "شرایط فنی مناسب نیست.",
        )

    def test_reject_creates_history(self):
        request = self.create_request()

        WorkRequestService.reject(
            request,
            self.reviewer,
            "تجهیز خارج از محدوده تعمیر است.",
        )

        history = WorkRequestStatusHistory.objects.get(
            work_request=request,
        )

        self.assertEqual(
            history.from_status,
            WorkRequest.Status.UNDER_REVIEW,
        )

        self.assertEqual(
            history.to_status,
            WorkRequest.Status.REJECTED,
        )

        self.assertEqual(
            history.changed_by,
            self.reviewer,
        )

        self.assertEqual(
            history.comment,
            "تجهیز خارج از محدوده تعمیر است.",
        )

    def test_reject_requires_reason(self):
        request = self.create_request()

        with self.assertRaises(ValidationError):
            WorkRequestService.reject(
                request,
                self.reviewer,
                "",
            )

        request.refresh_from_db()

        self.assertEqual(
            request.status,
            WorkRequest.Status.UNDER_REVIEW,
        )

    def test_reject_cannot_be_called_from_new(self):
        request = self.create_request(
            status=WorkRequest.Status.NEW,
        )

        with self.assertRaises(ValidationError):
            WorkRequestService.reject(
                request,
                self.reviewer,
                "Rejected",
            )

        request.refresh_from_db()

        self.assertEqual(
            request.status,
            WorkRequest.Status.NEW,
        )

    def test_reject_rolls_back_when_history_creation_fails(self):
        request = self.create_request()

        with patch(
            "work_management.services.WorkRequestStatusHistory.objects.create",
            side_effect=RuntimeError("history failure"),
        ):
            with self.assertRaises(RuntimeError):
                WorkRequestService.reject(
                    request,
                    self.reviewer,
                    "Rejected",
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
            request.rejection_reason,
            "",
        )

        self.assertEqual(
            WorkRequestStatusHistory.objects.filter(
                work_request=request,
            ).count(),
            0,
        )

    def test_under_review_request_can_be_returned_for_revision(self):
        request = self.create_request()

        WorkRequestService.return_for_revision(
            request,
            self.reviewer,
            "اطلاعات فنی ناقص است.",
        )

        request.refresh_from_db()

        self.assertEqual(
            request.status,
            WorkRequest.Status.RETURNED,
        )

        self.assertEqual(
            request.reviewed_by,
            self.reviewer,
        )

        self.assertIsNotNone(
            request.reviewed_at,
        )

        self.assertEqual(
            request.review_comment,
            "اطلاعات فنی ناقص است.",
        )

    def test_return_for_revision_creates_history(self):
        request = self.create_request()

        WorkRequestService.return_for_revision(
            request,
            self.reviewer,
            "لطفاً اطلاعات تجهیز را تکمیل کنید.",
        )

        history = WorkRequestStatusHistory.objects.get(
            work_request=request,
        )

        self.assertEqual(
            history.from_status,
            WorkRequest.Status.UNDER_REVIEW,
        )

        self.assertEqual(
            history.to_status,
            WorkRequest.Status.RETURNED,
        )

        self.assertEqual(
            history.changed_by,
            self.reviewer,
        )

        self.assertEqual(
            history.comment,
            "لطفاً اطلاعات تجهیز را تکمیل کنید.",
        )

    def test_return_for_revision_requires_comment(self):
        request = self.create_request()

        with self.assertRaises(ValidationError):
            WorkRequestService.return_for_revision(
                request,
                self.reviewer,
                "",
            )

        request.refresh_from_db()

        self.assertEqual(
            request.status,
            WorkRequest.Status.UNDER_REVIEW,
        )

    def test_return_for_revision_cannot_be_called_from_new(self):
        request = self.create_request(
            status=WorkRequest.Status.NEW,
        )

        with self.assertRaises(ValidationError):
            WorkRequestService.return_for_revision(
                request,
                self.reviewer,
                "اصلاح شود.",
            )

        request.refresh_from_db()

        self.assertEqual(
            request.status,
            WorkRequest.Status.NEW,
        )

    def test_return_for_revision_rolls_back_when_history_creation_fails(self):
        request = self.create_request()

        with patch(
            "work_management.services.WorkRequestStatusHistory.objects.create",
            side_effect=RuntimeError("history failure"),
        ):
            with self.assertRaises(RuntimeError):
                WorkRequestService.return_for_revision(
                    request,
                    self.reviewer,
                    "اصلاح اطلاعات.",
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
            request.review_comment,
            "",
        )

        self.assertEqual(
            WorkRequestStatusHistory.objects.filter(
                work_request=request,
            ).count(),
            0,
        )