
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import render
from django.utils import timezone
from identity.models import UserSiteAccess
from maintenance.models import WorkOrderTask
from django.utils import timezone
from organization.models import Site
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from work_orders.models import WorkOrder
from identity.models import UserSiteAccess
from maintenance.models import (
    WorkOrderTask,
    WorkOrderTaskTimeSegment,
    WorkOrderTaskExecutionReport,
)

from openpyxl import Workbook
from io import BytesIO
from django.http import HttpResponse
from io import BytesIO
from django.http import HttpResponse
from django.utils import timezone
from django.db.models import Sum
from .services import (
    create_task_execution_report,
    review_task_execution_report_by_supervisor,
    review_task_execution_report_by_final_approver,
    create_task_labor_entry,
    create_task_material_entry,
    create_task_tool_entry,
    create_task_external_service_entry,
)

from openpyxl import Workbook
from openpyxl.styles import Font, Alignment
from openpyxl.utils import get_column_letter
from .forms import (
    WorkOrderTaskExecutionReportForm,
    WorkOrderTaskLaborEntryForm,
    WorkOrderTaskMaterialEntryForm,
    WorkOrderTaskToolEntryForm,
    WorkOrderTaskExternalServiceEntryForm,
)
from work_management.services import WorkManagementService
from django.contrib.auth import get_user_model
from django.views.decorators.http import require_POST
from django.db import models


def get_task_status_label(status):
    labels = {
        "NOT_STARTED": "شروع‌نشده",
        "IN_PROGRESS": "در حال اجرا",
        "COMPLETED": "تکمیل‌شده",
        "SKIPPED": "صرف‌نظرشده",
        "PAUSED": "متوقف",
    }
    return labels.get(status, status or "—")


def build_task_status_timeline(task):
    histories = task.status_history.all().order_by(
        "created_at",
        "pk",
    )

    timeline = []

    for history in histories:
        timeline.append({
            "from_status": get_task_status_label(
                history.from_status
            ),
            "to_status": get_task_status_label(
                history.to_status
            ),
            "changed_by": history.changed_by,
            "comment": history.comment,
            "created_at": history.created_at,
        })

    return list(reversed(timeline))

@login_required
def task_performance_report(request):
    if not request.user.has_perm(
        "maintenance.view_task_performance_report"
    ):
        raise PermissionDenied

    if request.user.is_superuser:
        available_sites = Site.objects.filter(is_active=True)
    else:
        allowed_site_ids = UserSiteAccess.objects.filter(
            user=request.user,
            is_active=True,
        ).values_list("site_id", flat=True)

        available_sites = Site.objects.filter(
            id__in=allowed_site_ids,
            is_active=True,
        )

    selected_site = request.GET.get("site", "").strip()
    start_date = request.GET.get("start_date", "").strip()
    end_date = request.GET.get("end_date", "").strip()

    tasks = (
        WorkOrderTask.objects
        .select_related(
            "work_order",
            "assigned_to",
            "work_order__site",
        )
        .prefetch_related("time_segments")
        .filter(work_order__site__in=available_sites)
    )

    if selected_site:
        if available_sites.filter(id=selected_site).exists():
            tasks = tasks.filter(
                work_order__site_id=selected_site
            )
        else:
            selected_site = ""

    if start_date:
        tasks = tasks.filter(
            actual_start__date__gte=start_date
        )

    if end_date:
        tasks = tasks.filter(
            actual_start__date__lte=end_date
        )

    summary = {
        "total_tasks": 0,
        "completed_tasks": 0,
        "in_progress_tasks": 0,
        "not_started_tasks": 0,
        "planned_minutes": 0,
        "actual_work_minutes": 0,
        "actual_pause_minutes": 0,
        "variance_minutes": 0,
    }
    
    report_rows = []

    for task in tasks:
        planned_minutes = task.planned_duration_minutes
        summary["total_tasks"] += 1

        task_status = getattr(task, "status", None)

        if task_status == "COMPLETED":
            summary["completed_tasks"] += 1
        elif task_status == "IN_PROGRESS":
            summary["in_progress_tasks"] += 1
        elif task_status == "NOT_STARTED":
            summary["not_started_tasks"] += 1

        if planned_minutes is not None:
            summary["planned_minutes"] += planned_minutes

        actual_work_seconds = task.total_work_duration_seconds
        actual_pause_seconds = task.total_pause_duration_seconds

        actual_work_minutes = round(
            actual_work_seconds / 60,
            2,
        )

        actual_pause_minutes = round(
            actual_pause_seconds / 60,
            2,
        )

        summary["actual_work_minutes"] += actual_work_minutes
        summary["actual_pause_minutes"] += actual_pause_minutes

        variance_minutes = None

        if planned_minutes is not None:
            variance_minutes = round(
                actual_work_minutes - planned_minutes,
                2,
            )

        if variance_minutes is not None:
            summary["variance_minutes"] += variance_minutes
        pause_segments = [
            segment
            for segment in task.time_segments.all()
            if segment.segment_type == "PAUSE"
        ]

        pause_details = [
            {
                "reason_code": segment.reason_code,
                "duration_minutes": (
                    round(
                        (
                            (segment.ended_at or timezone.now())
                            - segment.started_at
                        ).total_seconds() / 60,
                        2,
                    )
                ),
            }
            for segment in pause_segments
        ]

        report_rows.append(
            {
                "task": task,
                "planned_minutes": planned_minutes,
                "actual_work_minutes": actual_work_minutes,
                "variance_minutes": variance_minutes,
                "actual_pause_minutes": actual_pause_minutes,
                "pause_count": len(pause_segments),
                "pause_details": pause_details,
            }
        )

        '''"report_rows": report_rows,
            "available_sites": available_sites,
            "selected_site": selected_site,
            "start_date": start_date,
            "end_date": end_date,'''
    context = {
        "tasks": tasks,
        "report_rows": report_rows,
        "summary": summary,
        "available_sites": available_sites,
        "selected_site": selected_site,
        "start_date": start_date,
        "end_date": end_date,
    }

    return render(
        request,
        "maintenance/task_performance_report.html",
        context,
    )

@login_required
def task_performance_report_export(request):
    if not request.user.has_perm(
        "maintenance.view_task_performance_report"
    ):
        raise PermissionDenied

    if request.user.is_superuser:
        available_sites = Site.objects.filter(is_active=True)
    else:
        allowed_site_ids = UserSiteAccess.objects.filter(
            user=request.user,
            is_active=True,
        ).values_list("site_id", flat=True)

        available_sites = Site.objects.filter(
            id__in=allowed_site_ids,
            is_active=True,
        )

    selected_site = request.GET.get("site", "").strip()
    start_date = request.GET.get("start_date", "").strip()
    end_date = request.GET.get("end_date", "").strip()

    tasks = (
        WorkOrderTask.objects
        .select_related(
            "work_order",
            "assigned_to",
            "work_order__site",
        )
        .prefetch_related("time_segments")
        .filter(work_order__site__in=available_sites)
    )

    if selected_site:
        if available_sites.filter(id=selected_site).exists():
            tasks = tasks.filter(
                work_order__site_id=selected_site
            )
        else:
            selected_site = ""

    if start_date:
        tasks = tasks.filter(
            actual_start__date__gte=start_date
        )

    if end_date:
        tasks = tasks.filter(
            actual_start__date__lte=end_date
        )

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Task Performance"
    worksheet.sheet_view.rightToLeft = True
    worksheet.freeze_panes = "A2"
    worksheet.auto_filter.ref = "A1:L1"


    headers = [
        "Work Order",
        "Task",
        "Site",
        "Assigned To",
        "Status",
        "Planned Minutes",
        "Actual Work Minutes",
        "Variance Minutes",
        "Actual Pause Minutes",
        "Pause Count",
        "Start Date",
        "End Date",
    ]
    
    worksheet.append(headers)
    for cell in worksheet[1]:
        cell.font = Font(bold=True)
        cell.alignment = Alignment(
            horizontal="center",
            vertical="center",
        )

    worksheet.row_dimensions[1].height = 30
    for task in tasks:
        planned_minutes = task.planned_duration_minutes

        actual_work_minutes = round(
            task.total_work_duration_seconds / 60,
            2,
        )

        actual_pause_minutes = round(
            task.total_pause_duration_seconds / 60,
            2,
        )

        variance_minutes = None

        if planned_minutes is not None:
            variance_minutes = round(
                actual_work_minutes - planned_minutes,
                2,
            )

        start_datetime = task.actual_start

        if start_datetime is not None and timezone.is_aware(start_datetime):
            start_datetime = timezone.make_naive(
                start_datetime,
                timezone.get_current_timezone(),
            )

        end_datetime = getattr(task, "actual_end", None)

        if end_datetime is not None and timezone.is_aware(end_datetime):
            end_datetime = timezone.make_naive(
                end_datetime,
                timezone.get_current_timezone(),
            )    

        worksheet.append(
            [
                str(task.work_order),
                str(task),
                str(task.work_order.site),
                str(task.assigned_to or ""),
                getattr(task, "status", ""),
                planned_minutes,
                actual_work_minutes,
                variance_minutes,
                actual_pause_minutes,
                task.time_segments.filter(
                    segment_type="PAUSE"
                ).count(),
                start_datetime,
                end_datetime,
            ]
        )

    for column in worksheet.columns:
        max_length = 0
        column_index = column[0].column
        column_letter = get_column_letter(column_index)

        for cell in column:
            value = str(cell.value or "")
            max_length = max(max_length, len(value))

        worksheet.column_dimensions[column_letter].width = min(
            max(max_length + 2, 12),
            40,
        )

    for row in worksheet.iter_rows(
        min_row=2,
        min_col=11,
        max_col=12,
    ):
        for cell in row:
            if cell.value is not None:
                cell.number_format = "yyyy-mm-dd hh:mm"

    output = BytesIO()
    workbook.save(output)
    output.seek(0)

    response = HttpResponse(
        output.getvalue(),
        content_type=(
            "application/vnd.openxmlformats-officedocument"
            ".spreadsheetml.sheet"
        ),
    )

    response["Content-Disposition"] = (
        'attachment; filename="task_performance_report.xlsx"'
    )

    return response


@login_required
def work_order_detail(request, pk):
    work_order = get_object_or_404(
        WorkOrder.objects.select_related(
            "site",
            "equipment",
            "functional_location",
            "source_request",
            "source_request__requested_by",
        ),
        pk=pk,
    )

    if not request.user.is_superuser:
        has_access = UserSiteAccess.objects.filter(
            user=request.user,
            site=work_order.site,
            is_active=True,
        ).exists()

        if not has_access:
            raise PermissionDenied

    tasks = (
        WorkOrderTask.objects
        .filter(work_order=work_order)
        .select_related("assigned_to")
        .order_by("sequence")
    )

    pause_reasons = WorkOrderTaskTimeSegment.PauseReason.choices

    return render(
        request,
        "maintenance/work_order_detail.html",
        {
            "work_order": work_order,
            "tasks": tasks,
            "pause_reasons": pause_reasons,
        },
    )


@login_required
def task_detail(request, pk):
    task = get_object_or_404(
        WorkOrderTask.objects
        .select_related(
            "work_order",
            "work_order__site",
            "work_order__equipment",
            "assigned_to",
        )
        .prefetch_related(
            "time_segments",
            "status_history",
            "assignment_history",
            "execution_reports",
            "labor_entries",
            "material_entries",
            "tool_entries",
            "external_service_entries",
        ),
        
        pk=pk,
    )

    if not request.user.is_superuser:
        has_access = UserSiteAccess.objects.filter(
            user=request.user,
            site=task.work_order.site,
            is_active=True,
        ).exists()

        if not has_access:
            raise PermissionDenied

    pause_reasons = WorkOrderTaskTimeSegment.PauseReason.choices

    # Labor
    labor_entries = task.labor_entries.all()

    labor_total_hours = (
        labor_entries.aggregate(
            total=Sum("hours")
        )["total"] or 0
    )

    labor_total_cost = sum(
        entry.total_cost
        for entry in labor_entries
    )

    # Material
    material_entries = task.material_entries.all()

    material_total_cost = sum(
        entry.total_cost
        for entry in material_entries
    )
    tool_entries = task.tool_entries.all()

    external_service_entries = task.external_service_entries.all()
    external_service_total_cost = sum(
        entry.total_cost
        for entry in external_service_entries
    )
    User = get_user_model()

    site_user_ids = UserSiteAccess.objects.filter(
        site_id=task.work_order.site_id,
        is_active=True,
        site__is_active=True,
    ).values_list("user_id", flat=True)

    technicians = (
        User.objects.filter(is_active=True)
        .filter(
            models.Q(pk__in=site_user_ids)
            | models.Q(is_superuser=True)
        )
        .order_by("username")
    )
    status_timeline = build_task_status_timeline(task)

    return render(
        request,
        "maintenance/task_detail.html",
        {
            "task": task,
            "pause_reasons": pause_reasons,

            "labor_entries": labor_entries,
            "labor_total_hours": labor_total_hours,
            "labor_total_cost": labor_total_cost,

            "material_entries": material_entries,
            "material_total_cost": material_total_cost,
            "tool_entries": tool_entries,
            "external_service_entries": external_service_entries,
            "external_service_total_cost": external_service_total_cost,
            "technicians": technicians,
            "status_timeline": status_timeline,
        },
    )

@login_required
def task_execution_report_create(request, pk):
    task = get_object_or_404(
        WorkOrderTask.objects
        .select_related(
            "work_order",
            "work_order__site",
        ),
        pk=pk,
    )

    if not request.user.is_superuser:
        has_access = UserSiteAccess.objects.filter(
            user=request.user,
            site=task.work_order.site,
            is_active=True,
        ).exists()

        if not has_access:
            raise PermissionDenied

    if request.method == "POST":
        form = WorkOrderTaskExecutionReportForm(request.POST)

        if form.is_valid():
            try:
                create_task_execution_report(
                    task=task,
                    actor=request.user,
                    cleaned_data=form.cleaned_data,
                )

                messages.success(
                    request,
                    "گزارش اجرای فعالیت با موفقیت ثبت شد.",
                )

                return redirect(
                    "maintenance:task_detail",
                    pk=task.pk,
                )

            except ValidationError as exc:
                messages.error(
                    request,
                    "; ".join(exc.messages),
                )

    else:
        form = WorkOrderTaskExecutionReportForm()

    return render(
        request,
        "maintenance/task_execution_report_form.html",
        {
            "task": task,
            "form": form,
        },
    )
    
def _task_execution_report_review(request, report_id, stage):
    report = get_object_or_404(
        WorkOrderTaskExecutionReport.objects.select_related(
            "task",
            "task__work_order",
            "task__work_order__site",
            "reported_by",
        ),
        pk=report_id,
    )

    work_order = report.task.work_order

    # بررسی دسترسی به سایت
    if not request.user.is_superuser:
        has_access = UserSiteAccess.objects.filter(
            user=request.user,
            site=work_order.site,
            is_active=True,
        ).exists()

        if not has_access:
            raise PermissionDenied

    # تعیین نقش و وضعیت مجاز
    if stage == "supervisor":
        if work_order.maintenance_supervisor_id != request.user.pk:
            raise PermissionDenied

        expected_status = (
            WorkOrderTaskExecutionReport.Status.SUBMITTED
        )

        review_service = review_task_execution_report_by_supervisor

    else:
        if work_order.final_approver_id != request.user.pk:
            raise PermissionDenied

        expected_status = (
            WorkOrderTaskExecutionReport.Status.SUPERVISOR_APPROVED
        )

        review_service = review_task_execution_report_by_final_approver

    if not request.user.has_perm(
        "maintenance.view_task_performance_report"
    ):
        raise PermissionDenied

    if report.status != expected_status:
        messages.error(
            request,
            "این گزارش در وضعیت فعلی قابل بررسی نیست.",
        )
        return redirect(
            "maintenance:task_detail",
            pk=report.task_id,
        )

    if request.method == "POST":
        action = request.POST.get("action")
        comment = request.POST.get("comment", "").strip()

        if action not in ("approve", "return"):
            messages.error(request, "عملیات انتخاب‌شده معتبر نیست.")

        else:
            try:
                review_service(
                    report_id=report.pk,
                    actor=request.user,
                    approve=(action == "approve"),
                    comment=comment,
                )

                messages.success(
                    request,
                    "بررسی گزارش با موفقیت ثبت شد.",
                )

                return redirect(
                    "maintenance:task_detail",
                    pk=report.task_id,
                )

            except ValidationError as exc:
                messages.error(
                    request,
                    "; ".join(exc.messages),
                )

    return render(
        request,
        "maintenance/task_execution_report_review.html",
        {
            "report": report,
            "stage": stage,
        },
    )


@login_required
def task_execution_report_supervisor_review(request, report_id):
    return _task_execution_report_review(
        request,
        report_id,
        "supervisor",
    )


@login_required
def task_execution_report_final_review(request, report_id):
    return _task_execution_report_review(
        request,
        report_id,
        "final",
    )

@login_required
def task_execution_report_pending_list(request, stage):
    if stage not in ("supervisor", "final"):
        raise PermissionDenied

    if not request.user.has_perm(
        "maintenance.view_task_performance_report"
    ):
        raise PermissionDenied

    if stage == "supervisor":
        status = WorkOrderTaskExecutionReport.Status.SUBMITTED
        reviewer_field = "task__work_order__maintenance_supervisor"
        review_url_name = (
            "maintenance:task_execution_report_supervisor_review"
        )
        page_title = "گزارش‌های منتظر بررسی سرپرست"

    else:
        status = (
            WorkOrderTaskExecutionReport.Status.SUPERVISOR_APPROVED
        )
        reviewer_field = "task__work_order__final_approver"
        review_url_name = (
            "maintenance:task_execution_report_final_review"
        )
        page_title = "گزارش‌های منتظر تأیید نهایی"

    reports = (
        WorkOrderTaskExecutionReport.objects
        .select_related(
            "task",
            "task__work_order",
            "task__work_order__site",
            "reported_by",
        )
        .filter(
            status=status,
            **{reviewer_field: request.user},
        )
        .order_by("-submitted_at")
    )

    if not request.user.is_superuser:
        accessible_site_ids = UserSiteAccess.objects.filter(
            user=request.user,
            is_active=True,
        ).values_list("site_id", flat=True)

        reports = reports.filter(
            task__work_order__site_id__in=accessible_site_ids
        )

    return render(
        request,
        "maintenance/task_execution_report_pending_list.html",
        {
            "reports": reports,
            "stage": stage,
            "review_url_name": review_url_name,
            "page_title": page_title,
        },
    )


@login_required
def task_execution_report_supervisor_pending_list(request):
    return task_execution_report_pending_list(request, "supervisor")


@login_required
def task_execution_report_final_pending_list(request):
    return task_execution_report_pending_list(request, "final")

def _task_execution_report_queue(request, stage):
    if not request.user.has_perm(
        "maintenance.view_task_performance_report"
    ):
        raise PermissionDenied

    if stage == "supervisor":
        status = WorkOrderTaskExecutionReport.Status.SUBMITTED
        reviewer_field = "task__work_order__maintenance_supervisor"

    else:
        status = (
            WorkOrderTaskExecutionReport.Status.SUPERVISOR_APPROVED
        )
        reviewer_field = "task__work_order__final_approver"

    reports = (
        WorkOrderTaskExecutionReport.objects
        .select_related(
            "task",
            "task__work_order",
            "task__work_order__site",
            "reported_by",
        )
        .filter(status=status)
    )

    if not request.user.is_superuser:
        reports = reports.filter(
            **{reviewer_field: request.user},
            task__work_order__site_id__in=UserSiteAccess.objects.filter(
                user=request.user,
                is_active=True,
            ).values("site_id"),
        )

    reports = reports.order_by("-submitted_at")

    return render(
        request,
        "maintenance/task_execution_report_queue.html",
        {
            "reports": reports,
            "stage": stage,
        },
    )


@login_required
def task_execution_report_supervisor_queue(request):
    return _task_execution_report_queue(request, "supervisor")


@login_required
def task_execution_report_final_queue(request):
    return _task_execution_report_queue(request, "final")

def _task_execution_report_review(request, report_id, stage):

    report = get_object_or_404(
        WorkOrderTaskExecutionReport.objects.select_related(
            "task",
            "task__work_order",
            "task__work_order__site",
            "reported_by",
        ),
        pk=report_id,
    )

    work_order = report.task.work_order

    # بررسی دسترسی سایت
    if not request.user.is_superuser:
        has_access = UserSiteAccess.objects.filter(
            user=request.user,
            site=work_order.site,
            is_active=True,
        ).exists()

        if not has_access:
            raise PermissionDenied

    # تعیین مرحله بررسی
    if stage == "supervisor":

        if work_order.maintenance_supervisor_id != request.user.pk:
            raise PermissionDenied

        expected_status = (
            WorkOrderTaskExecutionReport.Status.SUBMITTED
        )

        review_service = review_task_execution_report_by_supervisor

    else:

        if work_order.final_approver_id != request.user.pk:
            raise PermissionDenied

        expected_status = (
            WorkOrderTaskExecutionReport.Status.SUPERVISOR_APPROVED
        )

        review_service = review_task_execution_report_by_final_approver

    if not request.user.has_perm(
        "maintenance.view_task_performance_report"
    ):
        raise PermissionDenied

    if report.status != expected_status:
        messages.error(
            request,
            "این گزارش در وضعیت فعلی قابل بررسی نیست.",
        )

        return redirect(
            "maintenance:task_detail",
            pk=report.task_id,
        )

    if request.method == "POST":

        action = request.POST.get("action")
        comment = request.POST.get("comment", "").strip()

        if action not in ("approve", "return"):

            messages.error(
                request,
                "عملیات انتخاب‌شده معتبر نیست.",
            )

        else:

            try:

                review_service(
                    report_id=report.pk,
                    actor=request.user,
                    approve=(action == "approve"),
                    comment=comment,
                )

                messages.success(
                    request,
                    "بررسی گزارش با موفقیت ثبت شد.",
                )

                return redirect(
                    "maintenance:task_detail",
                    pk=report.task_id,
                )

            except ValidationError as exc:

                messages.error(
                    request,
                    "; ".join(exc.messages),
                )

    return render(
        request,
        "maintenance/task_execution_report_review.html",
        {
            "report": report,
            "stage": stage,
        },
    )


@login_required
def task_execution_report_supervisor_review(request, report_id):

    return _task_execution_report_review(
        request,
        report_id,
        "supervisor",
    )


@login_required
def task_execution_report_final_review(request, report_id):

    return _task_execution_report_review(
        request,
        report_id,
        "final",
    )


def _task_execution_report_queue(request, stage):

    if not request.user.has_perm(
        "maintenance.view_task_performance_report"
    ):
        raise PermissionDenied

    if stage == "supervisor":

        status = WorkOrderTaskExecutionReport.Status.SUBMITTED

        reviewer_field = (
            "task__work_order__maintenance_supervisor"
        )

    else:

        status = (
            WorkOrderTaskExecutionReport.Status.SUPERVISOR_APPROVED
        )

        reviewer_field = (
            "task__work_order__final_approver"
        )

    reports = (
        WorkOrderTaskExecutionReport.objects
        .select_related(
            "task",
            "task__work_order",
            "task__work_order__site",
            "reported_by",
        )
        .filter(status=status)
    )

    if not request.user.is_superuser:

        reports = reports.filter(
            **{
                reviewer_field: request.user,
            },
            task__work_order__site_id__in=(
                UserSiteAccess.objects.filter(
                    user=request.user,
                    is_active=True,
                ).values("site_id")
            ),
        )

    reports = reports.order_by("-submitted_at")

    return render(
        request,
        "maintenance/task_execution_report_queue.html",
        {
            "reports": reports,
            "stage": stage,
        },
    )


@login_required
def task_execution_report_supervisor_queue(request):

    return _task_execution_report_queue(
        request,
        "supervisor",
    )


@login_required
def task_execution_report_final_queue(request):

    return _task_execution_report_queue(
        request,
        "final",
    )

@login_required
def task_labor_entry_create(request, pk):
    task = get_object_or_404(
        WorkOrderTask.objects
        .select_related(
            "work_order",
            "work_order__site",
        ),
        pk=pk,
    )

    if not request.user.is_superuser:
        has_access = UserSiteAccess.objects.filter(
            user=request.user,
            site=task.work_order.site,
            is_active=True,
        ).exists()

        if not has_access:
            raise PermissionDenied

    if request.method == "POST":
        form = WorkOrderTaskLaborEntryForm(request.POST)

        if form.is_valid():
            create_task_labor_entry(
                task=task,
                actor=request.user,
                cleaned_data=form.cleaned_data,
            )

            messages.success(
                request,
                "ثبت نفر و زمان کار با موفقیت انجام شد.",
            )

            return redirect(
                "maintenance:task_detail",
                pk=task.pk,
            )
    else:
        form = WorkOrderTaskLaborEntryForm()

    return render(
        request,
        "maintenance/task_labor_entry_form.html",
        {
            "task": task,
            "form": form,
        },
    )

@login_required
def task_material_entry_create(request, pk):
    task = get_object_or_404(
        WorkOrderTask.objects
        .select_related(
            "work_order",
            "work_order__site",
        ),
        pk=pk,
    )

    if not request.user.is_superuser:
        has_access = UserSiteAccess.objects.filter(
            user=request.user,
            site=task.work_order.site,
            is_active=True,
        ).exists()

        if not has_access:
            raise PermissionDenied

    if request.method == "POST":
        form = WorkOrderTaskMaterialEntryForm(request.POST)

        if form.is_valid():
            create_task_material_entry(
                task=task,
                actor=request.user,
                cleaned_data=form.cleaned_data,
            )

            messages.success(
                request,
                "مصرف ماده / قطعه با موفقیت ثبت شد.",
            )

            return redirect(
                "maintenance:task_detail",
                pk=task.pk,
            )
    else:
        form = WorkOrderTaskMaterialEntryForm()

    return render(
        request,
        "maintenance/task_material_entry_form.html",
        {
            "task": task,
            "form": form,
        },
    )

@login_required
def task_tool_entry_create(request, pk):
    task = get_object_or_404(
        WorkOrderTask.objects
        .select_related(
            "work_order",
            "work_order__site",
        ),
        pk=pk,
    )

    if not request.user.is_superuser:
        has_access = UserSiteAccess.objects.filter(
            user=request.user,
            site=task.work_order.site,
            is_active=True,
        ).exists()

        if not has_access:
            raise PermissionDenied

    if request.method == "POST":
        form = WorkOrderTaskToolEntryForm(request.POST)

        if form.is_valid():
            create_task_tool_entry(
                task=task,
                actor=request.user,
                cleaned_data=form.cleaned_data,
            )

            messages.success(
                request,
                "ابزار مورد استفاده با موفقیت ثبت شد.",
            )

            return redirect(
                "maintenance:task_detail",
                pk=task.pk,
            )

    else:
        form = WorkOrderTaskToolEntryForm()

    return render(
        request,
        "maintenance/task_tool_entry_form.html",
        {
            "task": task,
            "form": form,
        },
    )

@login_required
def task_external_service_entry_create(request, pk):
    task = get_object_or_404(
        WorkOrderTask.objects
        .select_related(
            "work_order",
            "work_order__site",
        ),
        pk=pk,
    )

    if not request.user.is_superuser:
        has_access = UserSiteAccess.objects.filter(
            user=request.user,
            site=task.work_order.site,
            is_active=True,
        ).exists()

        if not has_access:
            raise PermissionDenied

    if request.method == "POST":
        form = WorkOrderTaskExternalServiceEntryForm(request.POST)

        if form.is_valid():
            create_task_external_service_entry(
                task=task,
                actor=request.user,
                cleaned_data=form.cleaned_data,
            )

            messages.success(
                request,
                "خدمت خارجی با موفقیت ثبت شد.",
            )

            return redirect(
                "maintenance:task_detail",
                pk=task.pk,
            )

    else:
        form = WorkOrderTaskExternalServiceEntryForm()

    return render(
        request,
        "maintenance/task_external_service_entry_form.html",
        {
            "task": task,
            "form": form,
        },
    )

def _get_accessible_task_or_404(user, pk):
    """
    دریافت فعالیت فقط در صورتی که کاربر به سایت دستورکار دسترسی داشته باشد.
    """
    task = get_object_or_404(
        WorkOrderTask.objects.select_related(
            "work_order",
            "work_order__site",
        ),
        pk=pk,
    )

    if not user.is_superuser:
        has_access = UserSiteAccess.objects.filter(
            user=user,
            site_id=task.work_order.site_id,
            is_active=True,
            site__is_active=True,
        ).exists()

        if not has_access:
            raise PermissionDenied

    return task


@login_required
def task_start(request, pk):
    if request.method != "POST":
        return redirect("maintenance:task_detail", pk=pk)

    task = _get_accessible_task_or_404(request.user, pk)

    try:
        WorkManagementService.start_task(
            task_id=task.pk,
            actor=request.user,
        )
        messages.success(request, "فعالیت با موفقیت شروع شد.")

    except ValidationError as exc:
        messages.error(request, "; ".join(exc.messages))

    return redirect("maintenance:task_detail", pk=pk)


@login_required
def task_pause(request, pk):
    if request.method != "POST":
        return redirect("maintenance:task_detail", pk=pk)

    task = _get_accessible_task_or_404(request.user, pk)

    pause_reason_code = request.POST.get(
        "pause_reason_code",
        "",
    ).strip()

    comment = request.POST.get(
        "comment",
        "",
    ).strip()

    if not pause_reason_code:
        messages.error(request, "علت توقف فعالیت را انتخاب کنید.")
        return redirect("maintenance:task_detail", pk=pk)

    try:
        WorkManagementService.pause_task(
            task_id=task.pk,
            actor=request.user,
            reason_code=pause_reason_code,
            comment=comment,
        )
        messages.success(request, "فعالیت متوقف شد.")

    except ValidationError as exc:
        messages.error(request, "; ".join(exc.messages))

    return redirect("maintenance:task_detail", pk=pk)


@login_required
def task_resume(request, pk):
    if request.method != "POST":
        return redirect("maintenance:task_detail", pk=pk)

    task = _get_accessible_task_or_404(request.user, pk)

    try:
        WorkManagementService.resume_task(
            task_id=task.pk,
            actor=request.user,
        )
        messages.success(request, "فعالیت مجدداً شروع شد.")

    except ValidationError as exc:
        messages.error(request, "; ".join(exc.messages))

    return redirect("maintenance:task_detail", pk=pk)


@login_required
def task_complete(request, pk):
    if request.method != "POST":
        return redirect("maintenance:task_detail", pk=pk)

    task = _get_accessible_task_or_404(request.user, pk)

    completion_note = request.POST.get(
        "completion_note",
        "",
    ).strip()

    try:
        WorkManagementService.complete_task(
            task_id=task.pk,
            actor=request.user,
            note=completion_note,
        )
        messages.success(request, "فعالیت با موفقیت تکمیل شد.")

    except ValidationError as exc:
        messages.error(request, "; ".join(exc.messages))

    return redirect("maintenance:task_detail", pk=pk)

@login_required
@require_POST
def task_assign(request, pk):
    task = _get_accessible_task_or_404(request.user, pk)

    assignee_id = request.POST.get("assignee", "").strip()
    comment = request.POST.get("comment", "").strip()

    if not assignee_id:
        messages.error(request, "انتخاب تکنسین الزامی است.")
        return redirect("maintenance:task_detail", pk=task.pk)

    User = get_user_model()

    site_user_ids = UserSiteAccess.objects.filter(
        site_id=task.work_order.site_id,
        is_active=True,
        site__is_active=True,
    ).values_list("user_id", flat=True)

    assignee = get_object_or_404(
        User.objects.filter(
            is_active=True,
        ).filter(
            models.Q(pk__in=site_user_ids)
            | models.Q(is_superuser=True)
        ),
        pk=assignee_id,
    )

    try:
        WorkManagementService.assign_task(
            task_id=task.pk,
            actor=request.user,
            assignee=assignee,
            comment=comment,
        )

        messages.success(
            request,
            f"فعالیت به {assignee} تخصیص داده شد.",
        )

    except ValidationError as exc:
        messages.error(request, "; ".join(exc.messages))

    return redirect("maintenance:task_detail", pk=task.pk)


@login_required
@require_POST
def task_skip(request, pk):
    task = _get_accessible_task_or_404(request.user, pk)

    reason = request.POST.get("reason", "").strip()

    if not reason:
        messages.error(request, "ثبت دلیل صرف‌نظر از فعالیت الزامی است.")
        return redirect("maintenance:task_detail", pk=task.pk)

    try:
        WorkManagementService.skip_task(
            task_id=task.pk,
            actor=request.user,
            reason=reason,
        )

        messages.success(
            request,
            "فعالیت با موفقیت به وضعیت صرف‌نظرشده تغییر کرد.",
        )

    except ValidationError as exc:
        messages.error(request, "; ".join(exc.messages))

    return redirect("maintenance:task_detail", pk=task.pk)    


