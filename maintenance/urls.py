from django.urls import path

from . import views


app_name = "maintenance"

urlpatterns = [
    path(
        "reports/task-performance/",
        views.task_performance_report,
        name="task_performance_report",
    ),

    path(
        "work-orders/<uuid:pk>/",
        views.work_order_detail,
        name="work_order_detail",
    ),

    path(
        "tasks/<uuid:pk>/",
        views.task_detail,
        name="task_detail",
    ),

    path(
        "tasks/<uuid:pk>/start/",
        views.task_start,
        name="task_start",
    ),

    path(
        "tasks/<uuid:pk>/pause/",
        views.task_pause,
        name="task_pause",
    ),

    path(
        "tasks/<uuid:pk>/resume/",
        views.task_resume,
        name="task_resume",
    ),

    path(
        "tasks/<uuid:pk>/complete/",
        views.task_complete,
        name="task_complete",
    ),
    path(
        "reports/task-performance/export/",
        views.task_performance_report_export,
        name="task_performance_report_export",
    ),
    path(
    "tasks/<uuid:pk>/execution-report/create/",
    views.task_execution_report_create,
    name="task_execution_report_create",
    ),
    path(
    "tasks/<uuid:pk>/labor-entry/create/",
    views.task_labor_entry_create,
    name="task_labor_entry_create",
    ),
    path(
    "tasks/<uuid:pk>/material-entry/create/",
    views.task_material_entry_create,
    name="task_material_entry_create",
    ),
    path(
    "tasks/<uuid:pk>/tool-entry/create/",
    views.task_tool_entry_create,
    name="task_tool_entry_create",
    ),
    path(
    "tasks/<uuid:pk>/external-service-entry/create/",
    views.task_external_service_entry_create,
    name="task_external_service_entry_create",
    ),
    path(
        "tasks/<uuid:pk>/assign/",
        views.task_assign,
        name="task_assign",
    ),

    path(
        "tasks/<uuid:pk>/skip/",
        views.task_skip,
        name="task_skip",
    ),
        path(
        "execution-reports/<uuid:report_id>/supervisor-review/",
        views.task_execution_report_supervisor_review,
        name="task_execution_report_supervisor_review",
    ),
    path(
        "execution-reports/<uuid:report_id>/final-review/",
        views.task_execution_report_final_review,
        name="task_execution_report_final_review",
    ),
        path(
        "execution-reports/pending/supervisor/",
        views.task_execution_report_supervisor_pending_list,
        name="task_execution_report_supervisor_pending_list",
    ),
    path(
        "execution-reports/pending/final/",
        views.task_execution_report_final_pending_list,
        name="task_execution_report_final_pending_list",
    ),
        path(
        "execution-reports/supervisor-queue/",
        views.task_execution_report_supervisor_queue,
        name="task_execution_report_supervisor_queue",
    ),
    path(
        "execution-reports/final-queue/",
        views.task_execution_report_final_queue,
        name="task_execution_report_final_queue",
    ),
]