from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase

from maintenance.models import (
    WorkOrderTask,
    WorkOrderTaskAssignmentHistory,
)
from organization.models import Organization, Site
from work_management.services import WorkOrderTaskService
from work_orders.models import WorkOrder


User = get_user_model()


class WorkOrderTaskAssignmentTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="assignment_user",
        )

        self.assignee_1 = User.objects.create_user(
            username="assignee_1",
        )

        self.assignee_2 = User.objects.create_user(
            username="assignee_2",
        )

        self.organization = Organization.objects.create(
            code="ASSIGN-ORG",
            name="Assignment Organization",
        )

        self.site = Site.objects.create(
            organization=self.organization,
            code="ASSIGN-SITE",
            name="Assignment Site",
        )

        self.work_order = WorkOrder.objects.create(
            site=self.site,
            title="Assignment Test Work Order",
            description="Assignment test",
            created_by=self.user,
            status=WorkOrder.Status.IN_PROGRESS,
        )

        self.task = WorkOrderTask.objects.create(
            work_order=self.work_order,
            sequence=1,
            title="Assignment Test Task",
            description="Assignment test task",
        )

    def test_assign_sets_assignee(self):
        WorkOrderTaskService.assign(
            self.task,
            self.user,
            self.assignee_1,
        )

        self.task.refresh_from_db()

        self.assertEqual(
            self.task.assigned_to,
            self.assignee_1,
        )

    def test_initial_assignment_creates_history(self):
        WorkOrderTaskService.assign(
            self.task,
            self.user,
            self.assignee_1,
            comment="Initial assignment",
        )

        histories = WorkOrderTaskAssignmentHistory.objects.filter(
            task=self.task,
        )

        self.assertEqual(histories.count(), 1)

        history = histories.first()

        self.assertIsNone(history.previous_assignee)

        self.assertEqual(
            history.new_assignee,
            self.assignee_1,
        )

        self.assertEqual(
            history.assigned_by,
            self.user,
        )

        self.assertEqual(
            history.comment,
            "Initial assignment",
        )

    def test_reassignment_records_previous_assignee(self):
        WorkOrderTaskService.assign(
            self.task,
            self.user,
            self.assignee_1,
        )

        WorkOrderTaskService.assign(
            self.task,
            self.user,
            self.assignee_2,
            comment="Reassigned",
        )

        self.task.refresh_from_db()

        self.assertEqual(
            self.task.assigned_to,
            self.assignee_2,
        )

        histories = (
            WorkOrderTaskAssignmentHistory.objects
            .filter(task=self.task)
            .order_by("created_at")
        )

        self.assertEqual(histories.count(), 2)

        first = histories[0]
        second = histories[1]

        self.assertIsNone(first.previous_assignee)
        self.assertEqual(
            first.new_assignee,
            self.assignee_1,
        )

        self.assertEqual(
            second.previous_assignee,
            self.assignee_1,
        )

        self.assertEqual(
            second.new_assignee,
            self.assignee_2,
        )

        self.assertEqual(
            second.comment,
            "Reassigned",
        )

    def test_multiple_reassignments_preserve_history(self):
        users = [
            self.assignee_1,
            self.assignee_2,
            self.user,
        ]

        for assignee in users:
            WorkOrderTaskService.assign(
                self.task,
                self.user,
                assignee,
            )

        histories = (
            WorkOrderTaskAssignmentHistory.objects
            .filter(task=self.task)
            .order_by("created_at")
        )

        self.assertEqual(histories.count(), 3)

        self.assertIsNone(
            histories[0].previous_assignee,
        )

        self.assertEqual(
            histories[0].new_assignee,
            self.assignee_1,
        )

        self.assertEqual(
            histories[1].previous_assignee,
            self.assignee_1,
        )

        self.assertEqual(
            histories[1].new_assignee,
            self.assignee_2,
        )

        self.assertEqual(
            histories[2].previous_assignee,
            self.assignee_2,
        )

        self.assertEqual(
            histories[2].new_assignee,
            self.user,
        )

    def test_assign_same_assignee_creates_history(self):
        WorkOrderTaskService.assign(
            self.task,
            self.user,
            self.assignee_1,
        )

        WorkOrderTaskService.assign(
            self.task,
            self.user,
            self.assignee_1,
            comment="Same assignee",
        )

        histories = WorkOrderTaskAssignmentHistory.objects.filter(
            task=self.task,
        )

        self.assertEqual(histories.count(), 2)

    def test_assignment_rolls_back_when_history_creation_fails(self):
        with patch(
            "work_management.services.WorkOrderTaskAssignmentHistory.objects.create",
            side_effect=RuntimeError("history failure"),
        ):
            with self.assertRaises(RuntimeError):
                WorkOrderTaskService.assign(
                    self.task,
                    self.user,
                    self.assignee_1,
                )

        self.task.refresh_from_db()

        self.assertIsNone(
            self.task.assigned_to,
        )

        self.assertEqual(
            WorkOrderTaskAssignmentHistory.objects.filter(
                task=self.task,
            ).count(),
            0,
        )

    def test_assignment_history_contains_assignment_actor(self):
        WorkOrderTaskService.assign(
            self.task,
            self.user,
            self.assignee_1,
        )

        history = WorkOrderTaskAssignmentHistory.objects.get(
            task=self.task,
        )

        self.assertEqual(
            history.assigned_by,
            self.user,
        )