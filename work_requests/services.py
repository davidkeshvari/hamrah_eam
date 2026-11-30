from django.db import transaction
from django.utils import timezone
from django.core.exceptions import PermissionDenied, ValidationError
from .models import WorkRequest, WorkRequestStatusHistory
from identity.models import UserDepartmentAssignment

ALLOWED_TRANSITIONS = {
    WorkRequest.Status.NEW: [
        WorkRequest.Status.UNDER_REVIEW,
        WorkRequest.Status.CANCELLED,
    ],

    WorkRequest.Status.UNDER_REVIEW: [
        WorkRequest.Status.APPROVED,
        WorkRequest.Status.REJECTED,
        WorkRequest.Status.RETURNED,
    ],

    WorkRequest.Status.RETURNED: [
        WorkRequest.Status.UNDER_REVIEW,
        WorkRequest.Status.CANCELLED,
    ],

    WorkRequest.Status.APPROVED: [
        WorkRequest.Status.CONVERTED,
        WorkRequest.Status.CANCELLED,
    ],

    WorkRequest.Status.REJECTED: [],
    WorkRequest.Status.CONVERTED: [],
    WorkRequest.Status.CANCELLED: [],
}

# ============================================================
# Workflow Authorization
# ============================================================

PRODUCTION_DEPARTMENT_CODES = {
    "PROD",
    "PRODUCTION",
}

MAINTENANCE_DEPARTMENT_CODES = {
    "MAINT",
    "MAINTENANCE",
}


def _is_active_assignment(assignment):
    """
    بررسی اعتبار زمانی عضویت در واحد.
    """

    now = timezone.now()

    if not assignment.is_active:
        return False

    if assignment.valid_from and assignment.valid_from > now:
        return False

    if assignment.valid_until and assignment.valid_until < now:
        return False

    return True


def _has_site_access(actor, site_id):
    """
    بررسی دسترسی فعال کاربر به سایت درخواست.
    """

    if actor.is_superuser:
        return True

    if not site_id:
        return False

    return actor.site_accesses.filter(
        site_id=site_id,
        is_active=True,
    ).exists()


def _has_department_role(
    *,
    actor,
    site_id,
    department_codes,
    role,
):
    """
    بررسی Role عملیاتی کاربر در یک واحد مشخص
    در همان سایت درخواست.
    """

    if actor.is_superuser:
        return True

    if not _has_site_access(actor, site_id):
        return False

    assignments = (
        UserDepartmentAssignment.objects
        .select_related("department")
        .filter(
            user_id=actor.pk,
            department__site_id=site_id,
            department__code__in=department_codes,
            role=role,
            is_active=True,
        )
    )

    return any(
        _is_active_assignment(assignment)
        for assignment in assignments
    )


def is_production_supervisor(*, actor, site_id):
    return _has_department_role(
        actor=actor,
        site_id=site_id,
        department_codes=PRODUCTION_DEPARTMENT_CODES,
        role=UserDepartmentAssignment.Role.SUPERVISOR,
    )


def is_production_superintendent(*, actor, site_id):
    return _has_department_role(
        actor=actor,
        site_id=site_id,
        department_codes=PRODUCTION_DEPARTMENT_CODES,
        role=UserDepartmentAssignment.Role.MANAGER,
    )


def is_maintenance_method_planning(*, actor, site_id):
    return _has_department_role(
        actor=actor,
        site_id=site_id,
        department_codes=MAINTENANCE_DEPARTMENT_CODES,
        role=UserDepartmentAssignment.Role.ENGINEER,
    )


def is_maintenance_superintendent(*, actor, site_id):
    return _has_department_role(
        actor=actor,
        site_id=site_id,
        department_codes=MAINTENANCE_DEPARTMENT_CODES,
        role=UserDepartmentAssignment.Role.MANAGER,
    )


def is_maintenance_supervisor(*, actor, site_id):
    return _has_department_role(
        actor=actor,
        site_id=site_id,
        department_codes=MAINTENANCE_DEPARTMENT_CODES,
        role=UserDepartmentAssignment.Role.SUPERVISOR,
    )

def can_perform_work_request_action(
        *,
        actor,
        work_request,
        action,
    ):
    """
    Authorization مرکزی Workflow درخواست کار.

    Permission + Role + Site Access
    همزمان بررسی می‌شوند.
    """

    if actor is None or not actor.is_active:
        return False

    permission_map = {
        "review": "work_requests.review_workrequest",
        "approve": "work_requests.approve_workrequest",
        "return": "work_requests.return_workrequest",
        "reject": "work_requests.reject_workrequest",
        "convert": "work_requests.convert_workrequest",
    }

    permission = permission_map.get(action)

    if not permission:
        return False

    if not actor.has_perm(permission):
        return False

    site_id = work_request.site_id

    if not _has_site_access(actor, site_id):
        return False

    if action == "review":
        return is_production_supervisor(
            actor=actor,
            site_id=site_id,
        )

    if action in {
        "approve",
        "return",
        "reject",
    }:
        return is_production_superintendent(
            actor=actor,
            site_id=site_id,
        )

    if action == "convert":
        return is_maintenance_method_planning(
            actor=actor,
            site_id=site_id,
        )

   

    return False    

@transaction.atomic
def create_work_request(*, requested_by, **request_data):
    """
    ایجاد درخواست کار جدید همراه با اعتبارسنجی
    و ثبت اولین تاریخچه وضعیت.
    """

    if (
        "status" in request_data
        and request_data["status"] != WorkRequest.Status.NEW
    ):
        raise ValidationError(
            "درخواست جدید باید با وضعیت NEW ثبت شود."
        )

    request_data.pop("status", None)

    work_request = WorkRequest(
        requested_by=requested_by,
        status=WorkRequest.Status.NEW,
        **request_data,
    )

    work_request.full_clean(exclude=["request_number"])
    work_request.save()

    WorkRequestStatusHistory.objects.create(
        work_request=work_request,
        from_status="",
        to_status=WorkRequest.Status.NEW,
        changed_by=requested_by,
        comment="ثبت اولیه درخواست",
    )

    return work_request

@transaction.atomic
def change_work_request_status(
        *,
        request_id,
        new_status,
        actor,
        comment="",
        allow_self_approve=False,
    ):
    if actor is None:
        raise ValidationError(
            "کاربر انجام‌دهنده عملیات مشخص نشده است."
        )

    if not actor.is_active:
        raise ValidationError(
            "کاربر غیرفعال اجازه انجام این عملیات را ندارد."
        )

    try:
        work_request = (
            WorkRequest.objects
            .select_for_update()
            .get(pk=request_id)
        )
    except WorkRequest.DoesNotExist:
        raise ValidationError(
            "درخواست کار موردنظر پیدا نشد."
        )

    old_status = work_request.status

    if old_status == new_status:
        raise ValidationError(
            "وضعیت جدید با وضعیت فعلی یکسان است."
        )

    allowed_statuses = ALLOWED_TRANSITIONS.get(
        old_status,
        [],
    )

    # Self-Approve تنها استثنای مجاز برای
    # NEW -> APPROVED است.
    is_self_approve_transition = (
            allow_self_approve
            and old_status == WorkRequest.Status.NEW
            and new_status == WorkRequest.Status.APPROVED
        )

    if (
        new_status not in allowed_statuses
        and not is_self_approve_transition
    ):
        raise ValidationError(
            f"تغییر وضعیت از {old_status} به {new_status} مجاز نیست."
        )



    if is_self_approve_transition:
        if actor.pk != work_request.requested_by_id:
            raise PermissionDenied(
                "فقط درخواست‌کننده می‌تواند درخواست خود را Self-Approve کند."
            )

        if not actor.has_perm(
            "work_requests.self_approve_workrequest"
        ):
            raise PermissionDenied(
                "شما مجوز تأیید خودکار درخواست کار را ندارید."
            )
    # -----------------------------
    # Validation for special states
    # -----------------------------

    if new_status == WorkRequest.Status.REJECTED:
        if not comment or not comment.strip():
            raise ValidationError(
                "برای رد درخواست، ثبت دلیل الزامی است."
            )


        # ---------------------------------------------------------
    # Workflow authorization
    # ---------------------------------------------------------

    if not is_self_approve_transition:

    
        action_by_status = {
            WorkRequest.Status.NEW: {
                WorkRequest.Status.UNDER_REVIEW: "review",
            },

            WorkRequest.Status.UNDER_REVIEW: {
                WorkRequest.Status.APPROVED: "approve",
                WorkRequest.Status.REJECTED: "reject",
                WorkRequest.Status.RETURNED: "return",
            },

            WorkRequest.Status.RETURNED: {
                WorkRequest.Status.UNDER_REVIEW: "review",
            },

            WorkRequest.Status.APPROVED: {
                WorkRequest.Status.CONVERTED: "convert",
            },
        }

        action = (
            action_by_status
            .get(old_status, {})
            .get(new_status)
        )

        if action:
            if not can_perform_work_request_action(
                actor=actor,
                work_request=work_request,
                action=action,
            ):
                raise PermissionDenied(
                    "کاربر مجوز لازم برای این عملیات "
                    "در Workflow درخواست کار را ندارد."
                )
    # -----------------------------
    # Update request
    # -----------------------------

    work_request.status = new_status

    if new_status == WorkRequest.Status.REJECTED:
        work_request.rejection_reason = comment.strip()

    elif new_status != WorkRequest.Status.REJECTED:
        if old_status == WorkRequest.Status.REJECTED:
            work_request.rejection_reason = ""

    work_request.full_clean(
        exclude=["request_number"]
    )

    work_request.save(
        update_fields=[
            "status",
            "rejection_reason",
            "updated_at",
        ]
    )

    # -----------------------------
    # History
    # -----------------------------

    WorkRequestStatusHistory.objects.create(
        work_request=work_request,
        from_status=old_status,
        to_status=new_status,
        changed_by=actor,
        comment=comment.strip(),
    )

    return work_request

def can_approve_work_request(actor, work_request):
    """
    بررسی امکان تأیید درخواست کار توسط
    Production Superintendent.
    """

    if actor is None or not actor.is_active:
        return False

    if (
        actor.pk == work_request.requested_by_id
        and actor.has_perm(
            "work_requests.self_approve_workrequest"
        )
    ):
        return True

    return can_perform_work_request_action(
        actor=actor,
        work_request=work_request,
        action="approve",
    )

def can_self_approve_work_request(request, actor):
    """
    بررسی امکان Self-Approve کردن درخواست کار.
    """

    if actor is None or not actor.is_active:
        return False

    if not actor.has_perm(
        "work_requests.self_approve_workrequest"
    ):
        return False

    if request.requested_by_id != actor.pk:
        return False

    if request.status != WorkRequest.Status.NEW:
        return False

    return True


@transaction.atomic
def self_approve_work_request(*, request, actor):
    """
    تأیید مستقیم درخواست توسط خود درخواست‌کننده.

    شرایط:
    - کاربر فعال باشد.
    - مجوز self_approve_workrequest داشته باشد.
    - درخواست متعلق به خود کاربر باشد.
    - وضعیت درخواست NEW باشد.

    پس از تأیید، تغییر وضعیت از طریق
    change_work_request_status انجام می‌شود تا
    تاریخچه وضعیت نیز ثبت شود.
    """

    if actor is None:
        raise ValidationError(
            "کاربر انجام‌دهنده عملیات مشخص نشده است."
        )

    if not actor.is_active:
        raise ValidationError(
            "کاربر غیرفعال اجازه Self-Approve ندارد."
        )

    if not actor.has_perm(
        "work_requests.self_approve_workrequest"
    ):
        raise PermissionDenied(
            "شما مجوز تأیید خودکار درخواست کار را ندارید."
        )

    if request.requested_by_id != actor.pk:
        raise PermissionDenied(
            "فقط درخواست‌کننده می‌تواند درخواست خود را Self-Approve کند."
        )

    if request.status != WorkRequest.Status.NEW:
        raise ValidationError(
            "فقط درخواست جدید قابل Self-Approve است."
        )

    return change_work_request_status(
        request_id=request.pk,
        actor=actor,
        new_status=WorkRequest.Status.APPROVED,
        allow_self_approve=True,
    )
WORK_REQUEST_ACTION_PERMISSIONS = {
    "review": "work_requests.review_work_request",
    "approve": "work_requests.approve_work_request",
    "return": "work_requests.return_work_request",
    "reject": "work_requests.reject_work_request",
    "convert": "work_requests.convert_work_request",
}    