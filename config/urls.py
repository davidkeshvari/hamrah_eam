from django.contrib import admin
from django.urls import path, include
from django.conf.urls.i18n import set_language


urlpatterns = [
    path("admin/", admin.site.urls),

    path("api/", include("assets.urls")),

    path("maintenance/", include("maintenance.urls")),

    path(
        "preventive-maintenance/",
        include("preventive_maintenance.urls"),
    ),

    path(
        "work-management/",
        include("work_management.urls"),
    ),

    path("i18n/setlang/", set_language, name="set_language"),
    path(
        "dashboard/",
        include("dashboard.urls"),
    ),
]