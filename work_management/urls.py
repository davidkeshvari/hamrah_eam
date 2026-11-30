
from django.urls import path

from . import views

app_name = "work_management"

urlpatterns = [
    path(
        "work-requests/",
        views.work_request_list,
        name="work_request_list",
    ),
    path(
        "work-orders/",
        views.work_order_list,
        name="work_order_list",
    ),
    path(
        "work-orders/create/",
        views.work_order_create,
        name="work_order_create",
    ),
    path(
        "tasks/",
        views.work_task_list,
        name="work_task_list",
    ),
    path(
        "work-requests/<uuid:pk>/",
        views.work_request_detail,
        name="work_request_detail",
    ),
    path(
        "work-orders/<uuid:pk>/",
        views.work_order_detail,
        name="work_order_detail",
    ),

    path(
        "work-orders/related-options/",
        views.work_order_related_options,
        name="work_order_related_options",
    ),
    path(
        "work-orders/<uuid:pk>/action/<str:action>/",
        views.work_order_action,
        name="work_order_action",
    ),
    path(
        "dashboard/",
        views.maintenance_dashboard,
        name="maintenance_dashboard",
    ),
    path(
        "work-requests/<uuid:pk>/review/<str:action>/",
        views.work_request_review,
        name="work_request_review",
    ),
    path(
        "work-requests/<uuid:pk>/convert/",
        views.work_request_convert,
        name="work_request_convert",
    ),

]
