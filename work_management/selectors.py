
from work_orders.models import WorkOrder
from work_requests.models import WorkRequest
from maintenance.models import WorkOrderTask


class WorkRequestSelector:

    @staticmethod
    def get(pk, sites=None):
        queryset = (
            WorkRequest.objects
            .select_related(
                "site",
                "equipment",
                "functional_location",
                "requested_by",
                "reviewed_by",
            )
        )

        if sites is not None:
            queryset = queryset.filter(site__in=sites)

        return queryset.get(pk=pk)

    @staticmethod
    def pending(sites=None):
        queryset = (
            WorkRequest.objects
            .filter(
                status=WorkRequest.Status.UNDER_REVIEW
            )
            .select_related(
                "site",
                "equipment",
                "functional_location",
                "requested_by",
            )
        )

        if sites is not None:
            queryset = queryset.filter(site__in=sites)

        return queryset.order_by("-requested_at")

    @staticmethod
    def all(sites=None):
        queryset = (
            WorkRequest.objects
            .select_related(
                "site",
                "equipment",
                "functional_location",
                "requested_by",
                "reviewed_by",
            )
        )

        if sites is not None:
            queryset = queryset.filter(site__in=sites)

        return queryset.order_by("-created_at")


class WorkOrderSelector:

    @staticmethod
    def get(pk, sites=None):
        queryset = (
            WorkOrder.objects
            .select_related(
                "site",
                "equipment",
                "functional_location",
                "created_by",
                "source_request",
                "source_request__requested_by",
            )
            .prefetch_related(
                "tasks",
                "status_history",
            )
        )

        if sites is not None:
            queryset = queryset.filter(site__in=sites)

        return queryset.get(pk=pk)

    @staticmethod
    def active(sites=None):
        queryset = (
            WorkOrder.objects
            .filter(
                status__in=[
                    WorkOrder.Status.PLANNED,
                    WorkOrder.Status.RELEASED,
                    WorkOrder.Status.IN_PROGRESS,
                    WorkOrder.Status.ON_HOLD,
                ]
            )
            .select_related(
                "site",
                "equipment",
                "functional_location",
            )
            .prefetch_related("tasks")
        )

        if sites is not None:
            queryset = queryset.filter(site__in=sites)

        return queryset.order_by("-created_at")

    @staticmethod
    def by_site(site):
        return (
            WorkOrder.objects
            .filter(site=site)
            .select_related(
                "site",
                "equipment",
                "functional_location",
                "created_by",
            )
            .prefetch_related(
                "tasks",
                "status_history",
            )
        )

    @staticmethod
    def all(sites=None):
        queryset = (
            WorkOrder.objects
            .select_related(
                "site",
                "equipment",
                "functional_location",
                "created_by",
            )
            .prefetch_related("tasks")
        )

        if sites is not None:
            queryset = queryset.filter(site__in=sites)

        return queryset.order_by("-created_at")


class WorkOrderTaskSelector:

    @staticmethod
    def get(pk, sites=None):
        queryset = (
            WorkOrderTask.objects
            .select_related(
                "work_order",
                "work_order__site",
                "work_order__equipment",
                "assigned_to",
                "completed_by",
            )
            .prefetch_related(
                "status_history",
                "time_segments",
            )
        )

        if sites is not None:
            queryset = queryset.filter(
                work_order__site__in=sites
            )

        return queryset.get(pk=pk)

    @staticmethod
    def active(sites=None):
        queryset = (
            WorkOrderTask.objects
            .select_related(
                "work_order",
                "work_order__site",
                "work_order__equipment",
                "assigned_to",
            )
            .filter(
                status__in=[
                    WorkOrderTask.Status.NOT_STARTED,
                    WorkOrderTask.Status.IN_PROGRESS,
                    WorkOrderTask.Status.PAUSED,
                ]
            )
        )

        if sites is not None:
            queryset = queryset.filter(
                work_order__site__in=sites
            )

        return queryset.order_by(
            "work_order__work_order_number",
            "sequence",
        )

    @staticmethod
    def by_work_order(work_order, sites=None):
        queryset = (
            WorkOrderTask.objects
            .filter(work_order=work_order)
            .select_related(
                "work_order",
                "assigned_to",
                "completed_by",
            )
            .prefetch_related(
                "status_history",
                "time_segments",
            )
        )

        if sites is not None:
            queryset = queryset.filter(
                work_order__site__in=sites
            )

        return queryset.order_by("sequence")
