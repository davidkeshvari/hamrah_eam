from django.core.exceptions import ValidationError
from django.db import transaction

from work_orders.models import WorkOrder, WorkOrderStatusHistory

def validate_work_order_closure(work_order):
    errors = {}

    tasks = work_order.tasks.all()

    # 1. حداقل یک Task
    if not tasks.exists():
        errors["tasks"] = (
            "برای بستن Work Order حداقل یک وظیفه تعمیراتی باید وجود داشته باشد."
        )
    else:
        # 2. همه Taskها باید Completed باشند
        incomplete_tasks = tasks.exclude(status="COMPLETED")

        if incomplete_tasks.exists():
            errors["tasks"] = (
                "تمام وظایف تعمیراتی باید قبل از بستن Work Order تکمیل شده باشند."
            )

        # 3. تمام Taskها باید Execution Report داشته باشند
        tasks_without_report = [
            task
            for task in tasks
            if not task.execution_reports.exists()
        ]

        if tasks_without_report:
            errors["execution_report"] = (
                "برای تمام وظایف تعمیراتی باید گزارش اجرای تعمیر ثبت شده باشد."
            )

    # 4. فقط Work Order تکمیل‌شده قابل بستن است
    if work_order.status != "COMPLETED":
        errors["status"] = (
            "فقط Work Order با وضعیت COMPLETED می‌تواند بسته شود."
        )

    if errors:
        raise ValidationError(errors)

    return True


@transaction.atomic
def close_work_order(work_order, actor=None, comment=""):
    validate_work_order_closure(work_order)

    old_status = work_order.status

    work_order.status = WorkOrder.Status.CLOSED

    work_order.save(
        update_fields=["status", "updated_at"]
    )

    WorkOrderStatusHistory.objects.create(
        work_order=work_order,
        from_status=old_status,
        to_status=WorkOrder.Status.CLOSED,
        changed_by=actor,
        comment=comment or "بستن دستور کار پس از تکمیل موفق",
    )

    return work_order