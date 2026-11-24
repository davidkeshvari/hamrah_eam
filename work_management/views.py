from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_http_methods

from assets.models import Equipment, FunctionalLocation
from identity.models import UserSiteAccess
from organization.models import Site
from work_orders.models import WorkOrder
from work_requests.models import WorkRequest
from organization.models import Department
from identity.models import UserDepartmentAssignment
from .forms import WorkOrderCreateForm
from .selectors import (
    WorkRequestSelector,
    WorkOrderSelector,
    WorkOrderTaskSelector,
)
from django.utils.dateparse import parse_datetime
from .services import WorkManagementService
from django.db.models import Count, Q
from django.utils import timezone

from maintenance.models import WorkOrderTask
from django.core.exceptions import ValidationError
from django.db import transaction

from work_orders.services import (
    create_work_order,
    WorkOrderResponsibilityService,
)
# =========================================================
# Access Control Helpers
# =========================================================
def get_work_order_status_label(status):
    labels = {
        "DRAFT": "پیش‌نویس",
        "PLANNED": "برنامه‌ریزی‌شده",
        "RELEASED": "آزادشده",
        "IN_PROGRESS": "در حال اجرا",
        "ON_HOLD": "متوقف",
        "COMPLETED": "تکمیل‌شده",
        "CLOSED": "بسته‌شده",
        "CANCELLED": "لغوشده",
    }
    return labels.get(status, status or "—")


def build_work_order_timeline(work_order):
    histories = work_order.status_history.all().order_by(
        "created_at",
        "pk",
    )

    timeline = []

    for history in histories:
        timeline.append({
            "from_status": get_work_order_status_label(
                history.from_status
            ),
            "to_status": get_work_order_status_label(
                history.to_status
            ),
            "changed_by": history.changed_by,
            "comment": history.comment,
            "created_at": history.created_at,
        })

    return list(reversed(timeline))

def get_user_accessible_sites(user):
    """
    سایت‌های فعال قابل دسترسی برای کاربر.
    Superuser به تمام سایت‌های فعال دسترسی دارد.
    """
    active_sites = Site.objects.filter(is_active=True)

    if user.is_superuser:
        return active_sites

    allowed_site_ids = UserSiteAccess.objects.filter(
        user=user,
        is_active=True,
        site__is_active=True,
    ).values_list("site_id", flat=True)

    return active_sites.filter(pk__in=allowed_site_ids)


def user_can_access_site(user, site_id):
    return get_user_accessible_sites(user).filter(
        pk=site_id
    ).exists()


def get_accessible_work_request_or_404(user, pk):
    try:
        return WorkRequestSelector.get(
            pk,
            sites=get_user_accessible_sites(user),
        )
    except (WorkRequest.DoesNotExist, ValueError):
        raise Http404


def get_accessible_work_order_or_404(user, pk):
    try:
        work_order = WorkOrderSelector.get(pk)
    except (WorkOrder.DoesNotExist, ValueError):
        raise Http404

    if not user_can_access_site(user, work_order.site_id):
        raise Http404

    return work_order


def require_model_permission(user, permission):
    if not user.has_perm(permission):
        raise PermissionDenied


# =========================================================
# Health Check
# =========================================================

@require_GET
def health_check(request):
    return JsonResponse({
        "module": "work_management",
        "status": "ok",
    })


# =========================================================
# Work Requests
# =========================================================

@login_required
@require_GET
def work_request_list(request):
    work_requests = WorkRequestSelector.pending(
        sites=get_user_accessible_sites(request.user)
    )

    return render(
        request,
        "work_management/work_request_list.html",
        {
            "work_requests": work_requests,
        },
    )


@login_required
@require_GET
def work_request_detail(request, pk):
    work_request = get_accessible_work_request_or_404(
        request.user,
        pk,
    )

    return render(
        request,
        "work_management/work_request_detail.html",
        {
            "work_request": work_request,
        },
    )


# =========================================================
# Work Orders
# =========================================================

@login_required
@require_GET
def work_order_list(request):
    work_orders = WorkOrderSelector.all().filter(
        site__in=get_user_accessible_sites(request.user)
    )

    return render(
        request,
        "work_management/work_order_list.html",
        {
            "work_orders": work_orders,
        },
    )


@login_required
@require_GET
def work_order_detail(request, pk):
    try:
        work_order = WorkOrderSelector.get(
            pk,
            sites=get_user_accessible_sites(request.user),
        )
    except WorkOrder.DoesNotExist:
        raise Http404

    status_timeline = build_work_order_timeline(work_order)

    return render(
        request,
        "work_management/work_order_detail.html",
        {
            "work_order": work_order,
            "status_timeline": status_timeline,
        },
    )

# =========================================================
# Work Order Tasks
# =========================================================

@login_required
@require_GET
def work_task_list(request):
    tasks = WorkOrderTaskSelector.active(
        sites=get_user_accessible_sites(request.user)
    )

    return render(
        request,
        "work_management/work_task_list.html",
        {
            "tasks": tasks,
        },
    )


# =========================================================
# Create Work Order
# =========================================================


@login_required
@require_http_methods(["GET", "POST"])
def work_order_create(request):
    require_model_permission(
        request.user,
        "work_orders.add_workorder",
    )

    available_sites = get_user_accessible_sites(request.user)

    if request.method == "POST":
        form = WorkOrderCreateForm(
            request.POST,
            user=request.user,
        )

        if form.is_valid():

            # کنترل مجدد دسترسی به سایت در سمت سرور
            site = form.cleaned_data["site"]

            if not user_can_access_site(
                request.user,
                site.pk,
            ):
                raise PermissionDenied

            try:
                with transaction.atomic():

                    # اطلاعات اصلی دستورکار
                    work_order = create_work_order(
                        created_by=request.user,
                        site=site,
                        equipment=form.cleaned_data["equipment"],
                        functional_location=form.cleaned_data[
                            "functional_location"
                        ],
                        title=form.cleaned_data["title"],
                        description=form.cleaned_data["description"],
                        work_type=form.cleaned_data["work_type"],
                        priority=form.cleaned_data["priority"],
                        planned_start=form.cleaned_data["planned_start"],
                        planned_end=form.cleaned_data["planned_end"],
                    )

                    # ثبت مسئولیت‌های دستورکار و تاریخچه آنها
                    WorkOrderResponsibilityService.assign_responsibilities(
                        work_order=work_order,
                        user=request.user,
                        execution_department=form.cleaned_data[
                            "execution_department"
                        ],
                        maintenance_supervisor=form.cleaned_data[
                            "maintenance_supervisor"
                        ],
                        final_approver=form.cleaned_data[
                            "final_approver"
                        ],
                        comment="تعیین مسئولیت‌ها هنگام ایجاد دستورکار",
                    )

                messages.success(
                    request,
                    f"دستورکار {work_order.work_order_number} با موفقیت ایجاد شد.",
                )

                return redirect(
                    "work_management:work_order_detail",
                    pk=work_order.pk,
                )

            except ValidationError as exc:
                form.add_error(None, exc)

    else:
        form = WorkOrderCreateForm(
            user=request.user,
        )

    return render(
        request,
        "work_management/work_order_form.html",
        {
            "form": form,
            "available_sites": available_sites,
            "page_title": "ایجاد دستورکار",
        },
    )


# =========================================================
# Work Order Related Options (AJAX)
# =========================================================

@login_required
@require_GET
def work_order_related_options(request):
    require_model_permission(
        request.user,
        "work_orders.add_workorder",
    )

    site_id = request.GET.get("site")
    department_id = request.GET.get("department")

    empty_response = {
        "equipment": [],
        "functional_locations": [],
        "execution_departments": [],
        "maintenance_supervisors": [],
        "final_approvers": [],
    }

    if not site_id:
        return JsonResponse(empty_response)

    try:
        site = (
            get_user_accessible_sites(request.user)
            .filter(pk=site_id)
            .first()
        )
    except (ValueError, ValidationError):
        site = None

    if site is None:
        return JsonResponse(empty_response)

    now = timezone.now()

    equipment = (
        Equipment.objects
        .filter(
            site=site,
            is_active=True,
        )
        .select_related("functional_location")
        .order_by("tag_number")
    )

    locations = (
        FunctionalLocation.objects
        .filter(
            site=site,
            is_active=True,
        )
        .order_by("code")
    )

    execution_departments = (
        Department.objects
        .filter(
            site=site,
            site__is_active=True,
            is_active=True,
        )
        .order_by("code")
    )

    final_approver_assignments = (
        UserDepartmentAssignment.objects
        .filter(
            department__site=site,
            department__is_active=True,
            department__site__is_active=True,
            role__in=[
                UserDepartmentAssignment.Role.MANAGER,
                UserDepartmentAssignment.Role.SUPERVISOR,
            ],
            is_active=True,
            valid_from__lte=now,
            user__is_active=True,
        )
        .filter(
            Q(valid_until__isnull=True)
            | Q(valid_until__gte=now)
        )
        .select_related(
            "user",
            "department",
        )
        .order_by(
            "user__username",
            "department__code",
        )
    )

    final_approvers = {}

    for assignment in final_approver_assignments:
        user_id = str(assignment.user_id)

        if user_id not in final_approvers:
            final_approvers[user_id] = {
                "id": user_id,
                "label": assignment.user.username,
            }

    maintenance_supervisors = []

    if department_id:
        try:
            department = (
                Department.objects
                .filter(
                    pk=department_id,
                    site=site,
                    site__is_active=True,
                    is_active=True,
                )
                .first()
            )
        except (ValueError, ValidationError):
            department = None

        if department is not None:
            supervisor_assignments = (
                UserDepartmentAssignment.objects
                .filter(
                    department=department,
                    department__site=site,
                    department__is_active=True,
                    department__site__is_active=True,
                    role=UserDepartmentAssignment.Role.SUPERVISOR,
                    is_active=True,
                    valid_from__lte=now,
                    user__is_active=True,
                )
                .filter(
                    Q(valid_until__isnull=True)
                    | Q(valid_until__gte=now)
                )
                .select_related(
                    "user",
                    "department",
                )
                .order_by("user__username")
            )

            maintenance_supervisors = [
                {
                    "id": str(assignment.user_id),
                    "label": assignment.user.username,
                }
                for assignment in supervisor_assignments
            ]

    return JsonResponse({
        "equipment": [
            {
                "id": str(item.pk),
                "label": str(item),
                "functional_location_id": (
                    str(item.functional_location_id)
                    if item.functional_location_id
                    else ""
                ),
            }
            for item in equipment
        ],
        "functional_locations": [
            {
                "id": str(item.pk),
                "label": str(item),
            }
            for item in locations
        ],
        "execution_departments": [
            {
                "id": str(item.pk),
                "label": str(item),
            }
            for item in execution_departments
        ],
        "maintenance_supervisors": maintenance_supervisors,
        "final_approvers": list(final_approvers.values()),
    })



@login_required
@require_http_methods(["POST"])
def work_order_action(request, pk, action):
    """
    اجرای عملیات گردش کار دستورکار.
    تمام عملیات فقط از طریق POST انجام می‌شوند.
    """

    require_model_permission(
        request.user,
        "work_orders.change_workorder",
    )

    work_order = get_accessible_work_order_or_404(
        request.user,
        pk,
    )

    comment = request.POST.get("comment", "").strip()
    reason = request.POST.get("reason", "").strip()

    try:
        if action == "plan":
            planned_start_raw = request.POST.get(
                "planned_start",
                "",
            ).strip()

            planned_end_raw = request.POST.get(
                "planned_end",
                "",
            ).strip()

            planned_start = (
                parse_datetime(planned_start_raw)
                if planned_start_raw
                else None
            )

            planned_end = (
                parse_datetime(planned_end_raw)
                if planned_end_raw
                else None
            )

            if planned_start_raw and planned_start is None:
                raise ValidationError("تاریخ شروع برنامه‌ریزی معتبر نیست.")

            if planned_end_raw and planned_end is None:
                raise ValidationError("تاریخ پایان برنامه‌ریزی معتبر نیست.")

            WorkManagementService.plan_work_order(
                work_order_id=work_order.pk,
                actor=request.user,
                planned_start=planned_start,
                planned_end=planned_end,
            )
            success_message = "دستورکار برنامه‌ریزی شد."

        elif action == "release":
            WorkManagementService.release_work_order(
                work_order_id=work_order.pk,
                actor=request.user,
            )
            success_message = "دستورکار آزاد شد."

        elif action == "start":
            WorkManagementService.start_work_order(
                work_order_id=work_order.pk,
                actor=request.user,
            )
            success_message = "اجرای دستورکار شروع شد."

        elif action == "hold":
            if not reason:
                raise ValidationError("علت توقف دستورکار الزامی است.")

            WorkManagementService.hold_work_order(
                work_order_id=work_order.pk,
                actor=request.user,
                reason=reason,
            )
            success_message = "دستورکار در وضعیت توقف قرار گرفت."

        elif action == "resume":
            WorkManagementService.resume_work_order(
                work_order_id=work_order.pk,
                actor=request.user,
                comment=comment,
            )
            success_message = "اجرای دستورکار از سر گرفته شد."

        elif action == "complete":
            WorkManagementService.complete_work_order(
                work_order_id=work_order.pk,
                actor=request.user,
                comment=comment,
            )
            success_message = "دستورکار تکمیل شد."

        elif action == "close":
            WorkManagementService.close_work_order(
                work_order_id=work_order.pk,
                actor=request.user,
                comment=comment,
            )
            success_message = "دستورکار بسته شد."

        elif action == "cancel":
            if not reason:
                raise ValidationError("علت لغو دستورکار الزامی است.")

            WorkManagementService.cancel_work_order(
                work_order_id=work_order.pk,
                actor=request.user,
                reason=reason,
            )
            success_message = "دستورکار لغو شد."

        else:
            raise Http404

        messages.success(request, success_message)

    except ValidationError as exc:
        messages.error(request, "; ".join(exc.messages))

    return redirect(
        "work_management:work_order_detail",
        pk=work_order.pk,
    )   

@login_required
@require_GET
def maintenance_dashboard(request):
    accessible_sites = get_user_accessible_sites(request.user)

    selected_site = request.GET.get("site", "").strip()

    # فقط سایت‌هایی که کاربر به آن‌ها دسترسی دارد
    if selected_site:
        if accessible_sites.filter(pk=selected_site).exists():
            selected_sites = accessible_sites.filter(pk=selected_site)
        else:
            selected_site = ""
            selected_sites = accessible_sites
    else:
        selected_sites = accessible_sites

    now = timezone.now()

    work_orders = (
        WorkOrder.objects
        .filter(site__in=selected_sites)
        .select_related(
            "site",
            "equipment",
            "created_by",
        )
    )

    tasks = (
        WorkOrderTask.objects
        .filter(work_order__site__in=selected_sites)
        .select_related(
            "work_order",
            "work_order__site",
            "assigned_to",
        )
    )

    active_work_orders = work_orders.filter(
        status__in=[
            "PLANNED",
            "RELEASED",
            "IN_PROGRESS",
            "ON_HOLD",
        ]
    )

    active_tasks = tasks.filter(
        status__in=[
            "NOT_STARTED",
            "IN_PROGRESS",
            "PAUSED",
        ]
    )

    overdue_work_orders = active_work_orders.filter(
        planned_end__lt=now,
    ).exclude(
        status="ON_HOLD",
    )

    # شاخص‌های اصلی
    kpis = {
        "total_work_orders": work_orders.count(),

        "active_work_orders": active_work_orders.count(),

        "in_progress_work_orders": work_orders.filter(
            status="IN_PROGRESS",
        ).count(),

        "on_hold_work_orders": work_orders.filter(
            status="ON_HOLD",
        ).count(),

        "completed_work_orders": work_orders.filter(
            status="COMPLETED",
        ).count(),

        "overdue_work_orders": overdue_work_orders.count(),

        "total_tasks": tasks.count(),

        "active_tasks": active_tasks.count(),

        "completed_tasks": tasks.filter(
            status="COMPLETED",
        ).count(),

        "skipped_tasks": tasks.filter(
            status="SKIPPED",
        ).count(),
    }

    # دستورکارهای اخیر
    recent_work_orders = (
        work_orders
        .order_by("-created_at")[:10]
    )

    # فعالیت‌های فعال تخصیص‌یافته به تکنسین‌ها
    assigned_tasks = (
        active_tasks
        .filter(assigned_to__isnull=False)
        .order_by(
            "work_order__planned_start",
            "work_order__work_order_number",
            "sequence",
        )[:12]
    )

    # دستورکارهای دارای تأخیر
    overdue_list = (
        overdue_work_orders
        .order_by("planned_end")[:10]
    )

    # دستورکارهای متوقف
    on_hold_list = (
        work_orders
        .filter(status="ON_HOLD")
        .order_by("-updated_at")[:10]
    )

    context = {
        "kpis": kpis,
        "available_sites": accessible_sites,
        "selected_site": selected_site,
        "recent_work_orders": recent_work_orders,
        "assigned_tasks": assigned_tasks,
        "overdue_work_orders": overdue_list,
        "on_hold_work_orders": on_hold_list,
        "dashboard_updated_at": now,
    }

    return render(
        request,
        "work_management/maintenance_dashboard.html",
        context,
    )     