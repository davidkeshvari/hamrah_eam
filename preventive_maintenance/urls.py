from django.urls import path
from . import views
from .views import pm_plan_create, pm_plan_detail, pm_plan_list

app_name = "preventive_maintenance"

urlpatterns = [
    path(
        "plans/",
        pm_plan_list,
        name="pm_plan_list",
    ),
    path(
        "plans/create/",
        pm_plan_create,
        name="pm_plan_create",
    ),
    path(
        "plans/<uuid:pk>/",
        pm_plan_detail,
        name="pm_plan_detail",
    ),
    path(
    "plans/<uuid:pk>/versions/create/",
    views.pm_plan_version_create,
    name="pm_plan_version_create",
    ),
    path(
    "plans/<uuid:pk>/versions/<uuid:version_pk>/activate/",
    views.pm_plan_version_activate,
    name="pm_plan_version_activate",
    ),
    path(
    "plans/<uuid:pk>/versions/<uuid:version_pk>/on-hold/",
    views.pm_plan_version_on_hold,
    name="pm_plan_version_on_hold",
    ),
    path(
    "plans/<uuid:pk>/versions/<uuid:version_pk>/resume/",
    views.pm_plan_version_resume,
    name="pm_plan_version_resume",
    ),
]