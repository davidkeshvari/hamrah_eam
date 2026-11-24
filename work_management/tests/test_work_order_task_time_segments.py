from django.contrib.auth import get_user_model
from django.test import TestCase

from maintenance.models import (
    WorkOrderTask,
    WorkOrderTaskTimeSegment,
)
from organization.models import Organization, Site
from work_management.services import WorkOrderTaskService
from work_orders.models import WorkOrder


User = get_user_model()


class WorkOrderTaskTimeSegmentTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="segment_user",
        )

        self.organization = Organization.objects.create(
            code="SEG-ORG",
            name="Segment Organization",
        )

        self.site = Site.objects.create(
            organization=self.organization,
            code="SEG-SITE",
            name="Segment Site",
        )

        self.work_order = WorkOrder.objects.create(
            site=self.site,
            title="Segment Test Work Order",
            description="Segment test",
            created_by=self.user,
            status=WorkOrder.Status.IN_PROGRESS,
        )

        self.task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="Segment Test Task",
            description="Segment test task",
        )

    def test_start_creates_one_open_work_segment(self):
        WorkOrderTaskService.start(
            self.task,
            self.user,
        )

        segments = WorkOrderTaskTimeSegment.objects.filter(
            task=self.task,
        )

        self.assertEqual(segments.count(), 1)

        segment = segments.first()

        self.assertEqual(
            segment.segment_type,
            WorkOrderTaskTimeSegment.SegmentType.WORK,
        )

        self.assertIsNotNone(segment.started_at)
        self.assertIsNone(segment.ended_at)

    def test_pause_closes_work_segment_and_creates_pause_segment(self):
        WorkOrderTaskService.start(
            self.task,
            self.user,
        )

        WorkOrderTaskService.pause(
            self.task,
            self.user,
            reason_code="BREAK",
            comment="Test pause",
        )

        segments = WorkOrderTaskTimeSegment.objects.filter(
            task=self.task,
        ).order_by("started_at")

        self.assertEqual(segments.count(), 2)

        work_segment = segments[0]
        pause_segment = segments[1]

        self.assertEqual(
            work_segment.segment_type,
            WorkOrderTaskTimeSegment.SegmentType.WORK,
        )

        self.assertIsNotNone(work_segment.ended_at)
        self.assertIsNotNone(work_segment.ended_by)

        self.assertEqual(
            pause_segment.segment_type,
            WorkOrderTaskTimeSegment.SegmentType.PAUSE,
        )

        self.assertIsNotNone(pause_segment.started_at)
        self.assertIsNone(pause_segment.ended_at)

    def test_resume_closes_pause_segment_and_creates_new_work_segment(self):
        WorkOrderTaskService.start(
            self.task,
            self.user,
        )

        WorkOrderTaskService.pause(
            self.task,
            self.user,
            reason_code="BREAK",
        )

        WorkOrderTaskService.resume(
            self.task,
            self.user,
        )

        segments = WorkOrderTaskTimeSegment.objects.filter(
            task=self.task,
        ).order_by("started_at")

        self.assertEqual(segments.count(), 3)

        work_segment_1 = segments[0]
        pause_segment = segments[1]
        work_segment_2 = segments[2]

        self.assertEqual(
            work_segment_1.segment_type,
            WorkOrderTaskTimeSegment.SegmentType.WORK,
        )

        self.assertIsNotNone(work_segment_1.ended_at)

        self.assertEqual(
            pause_segment.segment_type,
            WorkOrderTaskTimeSegment.SegmentType.PAUSE,
        )

        self.assertIsNotNone(pause_segment.ended_at)
        self.assertIsNotNone(pause_segment.ended_by)

        self.assertEqual(
            work_segment_2.segment_type,
            WorkOrderTaskTimeSegment.SegmentType.WORK,
        )

        self.assertIsNotNone(work_segment_2.started_at)
        self.assertIsNone(work_segment_2.ended_at)

    def test_complete_closes_open_work_segment(self):
        WorkOrderTaskService.start(
            self.task,
            self.user,
        )

        WorkOrderTaskService.complete(
            self.task,
            self.user,
            note="Completed",
        )

        segments = WorkOrderTaskTimeSegment.objects.filter(
            task=self.task,
        )

        self.assertEqual(segments.count(), 1)

        segment = segments.first()

        self.assertEqual(
            segment.segment_type,
            WorkOrderTaskTimeSegment.SegmentType.WORK,
        )

        self.assertIsNotNone(segment.ended_at)
        self.assertIsNotNone(segment.ended_by)

    def test_complete_after_pause_and_resume_closes_final_work_segment(self):
        WorkOrderTaskService.start(
            self.task,
            self.user,
        )

        WorkOrderTaskService.pause(
            self.task,
            self.user,
            reason_code="BREAK",
        )

        WorkOrderTaskService.resume(
            self.task,
            self.user,
        )

        WorkOrderTaskService.complete(
            self.task,
            self.user,
            note="Completed",
        )

        segments = WorkOrderTaskTimeSegment.objects.filter(
            task=self.task,
        ).order_by("started_at")

        self.assertEqual(segments.count(), 3)

        for segment in segments:
            self.assertIsNotNone(
                segment.ended_at,
            )

            self.assertIsNotNone(
                segment.ended_by,
            )

    def test_only_one_open_segment_exists_after_start(self):
        WorkOrderTaskService.start(
            self.task,
            self.user,
        )

        open_segments = WorkOrderTaskTimeSegment.objects.filter(
            task=self.task,
            ended_at__isnull=True,
        )

        self.assertEqual(open_segments.count(), 1)

    def test_only_one_open_segment_exists_after_pause(self):
        WorkOrderTaskService.start(
            self.task,
            self.user,
        )

        WorkOrderTaskService.pause(
            self.task,
            self.user,
            reason_code="BREAK",
        )

        open_segments = WorkOrderTaskTimeSegment.objects.filter(
            task=self.task,
            ended_at__isnull=True,
        )

        self.assertEqual(open_segments.count(), 1)

        self.assertEqual(
            open_segments.first().segment_type,
            WorkOrderTaskTimeSegment.SegmentType.PAUSE,
        )

    def test_only_one_open_segment_exists_after_resume(self):
        WorkOrderTaskService.start(
            self.task,
            self.user,
        )

        WorkOrderTaskService.pause(
            self.task,
            self.user,
            reason_code="BREAK",
        )

        WorkOrderTaskService.resume(
            self.task,
            self.user,
        )

        open_segments = WorkOrderTaskTimeSegment.objects.filter(
            task=self.task,
            ended_at__isnull=True,
        )

        self.assertEqual(open_segments.count(), 1)

        self.assertEqual(
            open_segments.first().segment_type,
            WorkOrderTaskTimeSegment.SegmentType.WORK,
        )