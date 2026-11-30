from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path

from . import views


app_name = "identity"


urlpatterns = [
    path(
        "login/",
        LoginView.as_view(
            template_name="registration/login.html"
        ),
        name="login",
    ),
    path(
        "logout/",
        LogoutView.as_view(),
        name="logout",
    ),

    path("users/", views.user_list, name="user_list"),
    path("users/create/", views.user_create, name="user_create"),
    path(
        "users/<uuid:pk>/edit/",
        views.user_edit,
        name="user_edit",
    ),
    path(
        "users/<uuid:pk>/password/",
        views.user_password_change,
        name="user_password_change",
    ),
    path(
        "users/<uuid:pk>/sites/add/",
        views.user_site_access_add,
        name="user_site_access_add",
    ),
    path(
        "users/<uuid:pk>/sites/<uuid:access_pk>/delete/",
        views.user_site_access_delete,
        name="user_site_access_delete",
    ),
    path(
        "users/<uuid:pk>/departments/add/",
        views.user_department_assignment_add,
        name="user_department_assignment_add",
    ),
    path(
        "users/<uuid:pk>/departments/<uuid:assignment_pk>/delete/",
        views.user_department_assignment_delete,
        name="user_department_assignment_delete",
    ),
    path(
        "users/<uuid:pk>/permissions/",
        views.user_permissions,
        name="user_permissions",
    ),
]