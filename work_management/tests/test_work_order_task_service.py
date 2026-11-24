from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase

from maintenance.models import (
    WorkOrderTask,
    WorkOrderTaskTimeSegment,
)
from organization.models import Organization, Site
from work_management.services import WorkOrderTaskService
from work_orders.models import WorkOrder


User = get_user_model()


class WorkOrderTaskServiceTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="task_service_user",
        )

        self.assignee = User.objects.create_user(
            username="task_service_assignee",
        )

        self.organization = Organization.objects.create(
            code="TASK-SVC-ORG",
            name="Task Service Organization",
        )

        self.site = Site.objects.create(
            organization=self.organization,
            code="TASK-SVC-SITE",
            name="Task Service Site",
        )

    def create_work_order(
        self,
        status=WorkOrder.Status.IN_PROGRESS,
    ):
        return WorkOrder.objects.create(
            site=self.site,
            title="Task Service Work Order",
            description="Task service test work order",
            created_by=self.user,
            status=status,
        )

    def create_task(
        self,
        status=WorkOrderTask.Status.NOT_STARTED,
        work_order=None,
    ):
        if work_order is None:
            work_order = self.create_work_order()

        return WorkOrderTask.objects.create(
            work_order=work_order,
            sequence=1,
            title="Test Task",
            description="Test task description",
            status=status,
        )

    # =========================================================
    # Transition Matrix
    # =========================================================

    def test_start_transitions_not_started_to_in_progress(self):
        task = self.create_task()

        result = WorkOrderTaskService.start(
            task,
            self.user,
        )

        result.refresh_from_db()

        self.assertEqual(
            result.status,
            WorkOrderTask.Status.IN_PROGRESS,
        )

        self.assertIsNotNone(
            result.actual_start,
        )

    def test_complete_transitions_in_progress_to_completed(self):
        task = self.create_task()

        WorkOrderTaskService.start(
            task,
            self.user,
        )

        task.refresh_from_db()

        result = WorkOrderTaskService.complete(
            task,
            self.user,
            note="Task completed.",
        )

        result.refresh_from_db()

        self.assertEqual(
            result.status,
            WorkOrderTask.Status.COMPLETED,
        )

        self.assertIsNotNone(
            result.actual_start,
        )

        self.assertIsNotNone(
            result.actual_end,
        )

        self.assertEqual(
            result.completed_by_id,
            self.user.id,
        )

        self.assertIsNotNone(
            result.completed_at,
        )

        self.assertEqual(
            result.completion_note,
            "Task completed.",
        )

    def test_skip_transitions_not_started_to_skipped(self):
        task = self.create_task()

        result = WorkOrderTaskService.skip(
            task,
            self.user,
            reason="Task not required.",
        )

        result.refresh_from_db()

        self.assertEqual(
            result.status,
            WorkOrderTask.Status.SKIPPED,
        )

        self.assertEqual(
            result.completion_note,
            "Task not required.",
        )

    def test_pause_transitions_in_progress_to_paused(self):
        task = self.create_task()

        WorkOrderTaskService.start(
            task,
            self.user,
        )

        task.refresh_from_db()

        result = WorkOrderTaskService.pause(
            task,
            self.user,
            reason_code="MATERIAL_WAIT",
            comment="Waiting for material.",
        )

        result.refresh_from_db()

        self.assertEqual(
            result.status,
            WorkOrderTask.Status.PAUSED,
        )

    def test_resume_transitions_paused_to_in_progress(self):
        task = self.create_task()

        WorkOrderTaskService.start(
            task,
            self.user,
        )

        task.refresh_from_db()

        WorkOrderTaskService.pause(
            task,
            self.user,
            reason_code="MATERIAL_WAIT",
            comment="Waiting for material.",
        )

        task.refresh_from_db()

        result = WorkOrderTaskService.resume(
            task,
            self.user,
            comment="Material received.",
        )

        result.refresh_from_db()

        self.assertEqual(
            result.status,
            WorkOrderTask.Status.IN_PROGRESS,
        )

    def test_skip_transitions_paused_to_skipped(self):
        task = self.create_task()

        WorkOrderTaskService.start(
            task,
            self.user,
        )

        task.refresh_from_db()

        WorkOrderTaskService.pause(
            task,
            self.user,
            reason_code="MATERIAL_WAIT",
            comment="Waiting for material.",
        )

        task.refresh_from_db()

        result = WorkOrderTaskService.skip(
            task,
            self.user,
            reason="Task cancelled.",
        )

        result.refresh_from_db()

        self.assertEqual(
            result.status,
            WorkOrderTask.Status.SKIPPED,
        )

    # =========================================================
    # Invalid Transitions
    # =========================================================

    def test_cannot_complete_not_started_task(self):
        task = self.create_task()

        with self.assertRaises(ValidationError):
            WorkOrderTaskService.complete(
                task,
                self.user,
                note="Invalid completion.",
            )

        task.refresh_from_db()

        self.assertEqual(
            task.status,
            WorkOrderTask.Status.NOT_STARTED,
        )

    def test_cannot_pause_not_started_task(self):
        task = self.create_task()

        with self.assertRaises(ValidationError):
            WorkOrderTaskService.pause(
                task,
                self.user,
                reason_code="MATERIAL_WAIT",
            )

        task.refresh_from_db()

        self.assertEqual(
            task.status,
            WorkOrderTask.Status.NOT_STARTED,
        )

    def test_cannot_resume_not_started_task(self):
        task = self.create_task()

        with self.assertRaises(ValidationError):
            WorkOrderTaskService.resume(
                task,
                self.user,
            )

        task.refresh_from_db()

        self.assertEqual(
            task.status,
            WorkOrderTask.Status.NOT_STARTED,
        )

    def test_cannot_complete_completed_task(self):
        task = self.create_task()

        WorkOrderTaskService.start(
            task,
            self.user,
        )

        task.refresh_from_db()

        WorkOrderTaskService.complete(
            task,
            self.user,
            note="Completed.",
        )

        task.refresh_from_db()

        with self.assertRaises(ValidationError):
            WorkOrderTaskService.complete(
                task,
                self.user,
                note="Second completion.",
            )

        task.refresh_from_db()

        self.assertEqual(
            task.status,
            WorkOrderTask.Status.COMPLETED,
        )

    def test_cannot_skip_without_reason(self):
        task = self.create_task()

        with self.assertRaises(ValidationError):
            WorkOrderTaskService.skip(
                task,
                self.user,
                reason="",
            )

        task.refresh_from_db()

        self.assertEqual(
            task.status,
            WorkOrderTask.Status.NOT_STARTED,
        )

    def test_cannot_pause_without_reason_code(self):
        task = self.create_task()

        WorkOrderTaskService.start(
            task,
            self.user,
        )

        task.refresh_from_db()

        with self.assertRaises(ValidationError):
            WorkOrderTaskService.pause(
                task,
                self.user,
                reason_code="",
            )

        task.refresh_from_db()

        self.assertEqual(
            task.status,
            WorkOrderTask.Status.IN_PROGRESS,
        )

    # =========================================================
    # Time Segment Lifecycle
    # =========================================================

    def test_start_creates_open_work_segment(self):
        task = self.create_task()

        WorkOrderTaskService.start(
            task,
            self.user,
        )

        segments = task.time_segments.all()

        self.assertEqual(
            segments.count(),
            1,
        )

        segment = segments.first()

        self.assertEqual(
            segment.segment_type,
            WorkOrderTaskTimeSegment.SegmentType.WORK,
        )

        self.assertIsNotNone(
            segment.started_at,
        )

        self.assertIsNone(
            segment.ended_at,
        )

    def test_pause_closes_work_segment_and_creates_pause_segment(self):
        task = self.create_task()

        WorkOrderTaskService.start(
            task,
            self.user,
        )

        task.refresh_from_db()

        WorkOrderTaskService.pause(
            task,
            self.user,
            reason_code="MATERIAL_WAIT",
            comment="Waiting for material.",
        )

        segments = list(
            task.time_segments.order_by("started_at")
        )

        self.assertEqual(
            len(segments),
            2,
        )

        work_segment = segments[0]
        pause_segment = segments[1]

        self.assertEqual(
            work_segment.segment_type,
            WorkOrderTaskTimeSegment.SegmentType.WORK,
        )

        self.assertIsNotNone(
            work_segment.ended_at,
        )

        self.assertEqual(
            pause_segment.segment_type,
            WorkOrderTaskTimeSegment.SegmentType.PAUSE,
        )

        self.assertIsNone(
            pause_segment.ended_at,
        )

    def test_resume_closes_pause_segment_and_creates_new_work_segment(
        self,
    ):
        task = self.create_task()

        WorkOrderTaskService.start(
            task,
            self.user,
        )

        task.refresh_from_db()

        WorkOrderTaskService.pause(
            task,
            self.user,
            reason_code="MATERIAL_WAIT",
        )

        task.refresh_from_db()

        WorkOrderTaskService.resume(
            task,
            self.user,
        )

        segments = list(
            task.time_segments.order_by("started_at")
        )

        self.assertEqual(
            len(segments),
            3,
        )

        self.assertIsNotNone(
            segments[0].ended_at,
        )

        self.assertIsNotNone(
            segments[1].ended_at,
        )

        self.assertIsNone(
            segments[2].ended_at,
        )

        self.assertEqual(
            segments[0].segment_type,
            WorkOrderTaskTimeSegment.SegmentType.WORK,
        )

        self.assertEqual(
            segments[1].segment_type,
            WorkOrderTaskTimeSegment.SegmentType.PAUSE,
        )

        self.assertEqual(
            segments[2].segment_type,
            WorkOrderTaskTimeSegment.SegmentType.WORK,
        )

    def test_complete_closes_open_work_segment(self):
        task = self.create_task()

        WorkOrderTaskService.start(
            task,
            self.user,
        )

        task.refresh_from_db()

        WorkOrderTaskService.complete(
            task,
            self.user,
            note="Completed.",
        )

        segments = list(
            task.time_segments.all()
        )

        self.assertEqual(
            len(segments),
            1,
        )

        self.assertIsNotNone(
            segments[0].ended_at,
        )

    # =========================================================
    # Assignment
    # =========================================================

    def test_assign_changes_assignee(self):
        task = self.create_task()

        result = WorkOrderTaskService.assign(
            task,
            self.user,
            self.assignee,
            comment="Assigned to technician.",
        )

        result.refresh_from_db()

        self.assertEqual(
            result.assigned_to_id,
            self.assignee.id,
        )

    def test_assign_creates_assignment_history(self):
        task = self.create_task()

        WorkOrderTaskService.assign(
            task,
            self.user,
            self.assignee,
            comment="Assigned to technician.",
        )

        history = task.assignment_history.order_by(
            "created_at"
        ).first()

        self.assertIsNotNone(history)

        self.assertIsNone(
            history.previous_assignee,
        )

        self.assertEqual(
            history.new_assignee_id,
            self.assignee.id,
        )

        self.assertEqual(
            history.assigned_by_id,
            self.user.id,
        )

        self.assertEqual(
            history.comment,
            "Assigned to technician.",
        )

    # =========================================================
    # Transaction Rollback
    # =========================================================

    def test_start_rolls_back_when_status_history_creation_fails(
        self,
    ):
        task = self.create_task()

        with patch(
            "work_management.services.WorkOrderTaskStatusHistory.objects.create",
            side_effect=RuntimeError(
                "status history creation failed"
            ),
        ):
            with self.assertRaises(RuntimeError):
                WorkOrderTaskService.start(
                    task,
                    self.user,
                )

        task.refresh_from_db()

        self.assertEqual(
            task.status,
            WorkOrderTask.Status.NOT_STARTED,
        )

        self.assertIsNone(
            task.actual_start,
        )

        self.assertEqual(
            task.time_segments.count(),
            0,
        )

    def test_complete_rolls_back_when_status_history_creation_fails(
        self,
    ):
        task = self.create_task()

        WorkOrderTaskService.start(
            task,
            self.user,
        )

        task.refresh_from_db()

        with patch(
            "work_management.services.WorkOrderTaskStatusHistory.objects.create",
            side_effect=RuntimeError(
                "status history creation failed"
            ),
        ):
            with self.assertRaises(RuntimeError):
                WorkOrderTaskService.complete(
                    task,
                    self.user,
                    note="Completion should rollback.",
                )

        task.refresh_from_db()

        self.assertEqual(
            task.status,
            WorkOrderTask.Status.IN_PROGRESS,
        )

        self.assertIsNone(
            task.actual_end,
        )

        self.assertIsNone(
            task.completed_at,
        )

        self.assertIsNone(
            task.completed_by,
        )

        self.assertEqual(
            task.completion_note,
            "",
        )

        open_segments = task.time_segments.filter(
            ended_at__isnull=True
        )

        self.assertEqual(
            open_segments.count(),
            1,
        )

    def test_pause_rolls_back_when_status_history_creation_fails(
        self,
    ):
        task = self.create_task()

        WorkOrderTaskService.start(
            task,
            self.user,
        )

        task.refresh_from_db()

        with patch(
            "work_management.services.WorkOrderTaskStatusHistory.objects.create",
            side_effect=RuntimeError(
                "status history creation failed"
            ),
        ):
            with self.assertRaises(RuntimeError):
                WorkOrderTaskService.pause(
                    task,
                    self.user,
                    reason_code="MATERIAL_WAIT",
                    comment="Pause should rollback.",
                )

        task.refresh_from_db()

        self.assertEqual(
            task.status,
            WorkOrderTask.Status.IN_PROGRESS,
        )

        segments = task.time_segments.all()

        self.assertEqual(
            segments.count(),
            1,
        )

        self.assertIsNone(
            segments.first().ended_at,
        )

    def test_resume_rolls_back_when_status_history_creation_fails(
        self,
    ):
        task = self.create_task()

        WorkOrderTaskService.start(
            task,
            self.user,
        )

        task.refresh_from_db()

        WorkOrderTaskService.pause(
            task,
            self.user,
            reason_code="MATERIAL_WAIT",
        )

        task.refresh_from_db()

        with patch(
            "work_management.services.WorkOrderTaskStatusHistory.objects.create",
            side_effect=RuntimeError(
                "status history creation failed"
            ),
        ):
            with self.assertRaises(RuntimeError):
                WorkOrderTaskService.resume(
                    task,
                    self.user,
                )

        task.refresh_from_db()

        self.assertEqual(
            task.status,
            WorkOrderTask.Status.PAUSED,
        )

        segments = list(
            task.time_segments.order_by("started_at")
        )

        self.assertEqual(
            len(segments),
            2,
        )

        self.assertIsNotNone(
            segments[0].ended_at,
        )

        self.assertIsNone(
            segments[1].ended_at,
        )

    def test_skip_rolls_back_when_status_history_creation_fails(
        self,
    ):
        task = self.create_task()

        with patch(
            "work_management.services.WorkOrderTaskStatusHistory.objects.create",
            side_effect=RuntimeError(
                "status history creation failed"
            ),
        ):
            with self.assertRaises(RuntimeError):
                WorkOrderTaskService.skip(
                    task,
                    self.user,
                    reason="Skip should rollback.",
                )

        task.refresh_from_db()

        self.assertEqual(
            task.status,
            WorkOrderTask.Status.NOT_STARTED,
        )

        self.assertEqual(
            task.completion_note,
            "",
        )