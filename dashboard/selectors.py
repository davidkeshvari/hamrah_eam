
from django.db.models import Count

from work_requests.models import WorkRequest
from work_orders.models import WorkOrder
from maintenance.models import WorkOrderTask
from identity.models import UserSiteAccess


class DashboardSelector:

    # -------------------------------------------------
    # SITE ACCESS
    # -------------------------------------------------

    @staticmethod
    def get_accessible_site_ids(user):

        if user.is_superuser:
            return None

        return UserSiteAccess.objects.filter(
            user=user,
            is_active=True,
        ).values_list(
            "site_id",
            flat=True,
        )

    @classmethod
    def get_work_orders_queryset(cls, user):

        queryset = WorkOrder.objects.all()

        site_ids = cls.get_accessible_site_ids(user)

        if site_ids is not None:
            queryset = queryset.filter(
                site_id__in=site_ids
            )

        return queryset

    @classmethod
    def get_work_requests_queryset(cls, user):

        queryset = WorkRequest.objects.all()

        site_ids = cls.get_accessible_site_ids(user)

        if site_ids is not None:
            queryset = queryset.filter(
                site_id__in=site_ids
            )

        return queryset

    @classmethod
    def get_tasks_queryset(cls, user):

        queryset = WorkOrderTask.objects.filter(
            work_order__in=cls.get_work_orders_queryset(user)
        )

        return queryset

    # -------------------------------------------------
    # KPI
    # -------------------------------------------------

    @classmethod
    def get_kpis(cls, user):

        work_orders = cls.get_work_orders_queryset(user)
        work_requests = cls.get_work_requests_queryset(user)
        tasks = cls.get_tasks_queryset(user)

        return {
            "work_requests": work_requests.count(),

            "work_orders": work_orders.count(),

            "draft_work_orders": work_orders.filter(
                status="DRAFT"
            ).count(),

            "closed_work_orders": work_orders.filter(
                status="CLOSED"
            ).count(),

            "not_started_tasks": tasks.filter(
                status="NOT_STARTED"
            ).count(),

            "in_progress_tasks": tasks.filter(
                status="IN_PROGRESS"
            ).count(),

            "completed_tasks": tasks.filter(
                status="COMPLETED"
            ).count(),

            "paused_tasks": tasks.filter(
                status="PAUSED"
            ).count(),
        }

    # -------------------------------------------------
    # WORK ORDER STATUS
    # -------------------------------------------------

    @classmethod
    def get_work_order_status_summary(cls, user):

        return (
            cls.get_work_orders_queryset(user)
            .values("status")
            .annotate(total=Count("id"))
            .order_by("status")
        )

    # -------------------------------------------------
    # TASK STATUS
    # -------------------------------------------------

    @classmethod
    def get_task_status_summary(cls, user):

        return (
            cls.get_tasks_queryset(user)
            .values("status")
            .annotate(total=Count("id"))
            .order_by("status")
        )

    # -------------------------------------------------
    # MY TASKS
    # -------------------------------------------------

    @classmethod
    def get_my_tasks(cls, user, limit=10):

        return (
            cls.get_tasks_queryset(user)
            .filter(assigned_to=user)
            .select_related(
                "work_order",
                "work_order__site",
                "work_order__equipment",
            )
            .order_by("-created_at")[:limit]
        )

    # -------------------------------------------------
    # RECENT WORK ORDERS
    # -------------------------------------------------

    @classmethod
    def get_recent_work_orders(cls, user, limit=10):

        return (
            cls.get_work_orders_queryset(user)
            .select_related(
                "site",
                "equipment",
                "functional_location",
                "created_by",
            )
            .order_by("-created_at")[:limit]
        )
