from .models import WorkOrder


WORK_ORDER_TRANSITIONS = {
    WorkOrder.Status.DRAFT: {
        WorkOrder.Status.PLANNED,
        WorkOrder.Status.CANCELLED,
    },

    WorkOrder.Status.PLANNED: {
        WorkOrder.Status.RELEASED,
        WorkOrder.Status.DRAFT,
        WorkOrder.Status.CANCELLED,
    },

    WorkOrder.Status.RELEASED: {
        WorkOrder.Status.IN_PROGRESS,
        WorkOrder.Status.ON_HOLD,
        WorkOrder.Status.CANCELLED,
    },

    WorkOrder.Status.IN_PROGRESS: {
        WorkOrder.Status.ON_HOLD,
        WorkOrder.Status.COMPLETED,
        WorkOrder.Status.CANCELLED,
    },

    WorkOrder.Status.ON_HOLD: {
        WorkOrder.Status.IN_PROGRESS,
        WorkOrder.Status.CANCELLED,
    },

    WorkOrder.Status.COMPLETED: {
        WorkOrder.Status.CLOSED,
    },

    WorkOrder.Status.CLOSED: set(),

    WorkOrder.Status.CANCELLED: set(),
}