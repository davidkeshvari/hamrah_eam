from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import SetPasswordForm
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.contrib import messages
from django.views.decorators.http import require_POST
from .forms import (
    UserCreateForm,
    UserPasswordChangeForm,
    UserUpdateForm,
    UserSiteAccessForm,
    UserDepartmentAssignmentForm,
    UserPermissionForm,
)

from .models import (
    UserSiteAccess,
    UserDepartmentAssignment,
)

User = get_user_model()


def require_user_management_permission(user):
    """
    فعلاً مدیریت کاربران فقط برای Superuser مجاز است.
    بعداً به Permission اختصاصی منتقل می‌شود.
    """
    if not user.is_superuser:
        raise PermissionDenied


@login_required
def user_list(request):
    require_user_management_permission(request.user)

    users = (
        User.objects
        .prefetch_related(
            "site_accesses__site",
            "department_assignments__department",
        )
        .all()
        .order_by("username")
    )

    search = request.GET.get("q", "").strip()
    status = request.GET.get("status", "").strip()

    if search:
        users = users.filter(
            Q(username__icontains=search)
            | Q(first_name__icontains=search)
            | Q(last_name__icontains=search)
            | Q(email__icontains=search)
            | Q(employee_no__icontains=search)
        )

    if status == "active":
        users = users.filter(is_active=True)

    elif status == "inactive":
        users = users.filter(is_active=False)

    return render(
        request,
        "identity/user_list.html",
        {
            "users": users,
            "search": search,
            "status": status,
        },
    )


@login_required
def user_create(request):
    require_user_management_permission(request.user)

    if request.method == "POST":
        form = UserCreateForm(request.POST)

        if form.is_valid():
            user = form.save()
            messages.success(
                request,
                "کاربر جدید با موفقیت ایجاد شد.",
            )
            return redirect(
                "identity:user_edit",
                pk=user.pk,
            )

    else:
        form = UserCreateForm()

    return render(
        request,
        "identity/user_form.html",
        {
            "form": form,
            "page_title": "ایجاد کاربر",
            "submit_label": "ایجاد کاربر",
        },
    )


@login_required
def user_edit(request, pk):
    require_user_management_permission(request.user)

    user = get_object_or_404(
        User.objects.prefetch_related(
            "site_accesses__site",
            "department_assignments__department__site",
        ),
        pk=pk,
    )

    if request.method == "POST":
        form = UserUpdateForm(
            request.POST,
            instance=user,
        )

        if form.is_valid():
            form.save()

            messages.success(
                request,
                "اطلاعات کاربر با موفقیت به‌روزرسانی شد.",
            )

            return redirect(
                "identity:user_edit",
                pk=user.pk,
            )

    else:
        form = UserUpdateForm(
            instance=user,
        )

    return render(
        request,
        "identity/user_form.html",
        {
            "form": form,
            "user_object": user,
            "page_title": "ویرایش کاربر",
            "submit_label": "ذخیره تغییرات",
        },
    )


@login_required
def user_password_change(request, pk):
    require_user_management_permission(request.user)

    user = get_object_or_404(
        User,
        pk=pk,
    )

    if request.method == "POST":
        form = UserPasswordChangeForm(
            user,
            request.POST,
        )

        if form.is_valid():
            form.save()

            return redirect(
                "identity:user_edit",
                pk=user.pk,
            )

    else:
        form = UserPasswordChangeForm(user)

    return render(
        request,
        "identity/user_password_change.html",
        {
            "form": form,
            "user_object": user,
        },
    )

@login_required
def user_site_access_add(request, pk):
    require_user_management_permission(request.user)

    user = get_object_or_404(
        User,
        pk=pk,
    )

    if request.method == "POST":
        form = UserSiteAccessForm(
            request.POST,
            user=user,
        )

        if form.is_valid():
            access = form.save(commit=False)
            access.user = user
            access.save()

            return redirect(
                "identity:user_edit",
                pk=user.pk,
            )

    else:
        form = UserSiteAccessForm(
            user=user,
        )

    return render(
        request,
        "identity/user_site_access_form.html",
        {
            "form": form,
            "user_object": user,
        },
    )


@login_required
@require_POST
def user_site_access_delete(request, pk, access_pk):
    require_user_management_permission(request.user)

    user = get_object_or_404(
        User,
        pk=pk,
    )

    access = get_object_or_404(
        UserSiteAccess,
        pk=access_pk,
        user=user,
    )

    if request.method == "POST":
        access.delete()

    return redirect(
        "identity:user_edit",
        pk=user.pk,
    )


@login_required
def user_department_assignment_add(request, pk):
    require_user_management_permission(request.user)

    user = get_object_or_404(
        User,
        pk=pk,
    )

    if request.method == "POST":
        form = UserDepartmentAssignmentForm(
            request.POST,
            user=user,
        )

        if form.is_valid():
            assignment = form.save(commit=False)
            assignment.user = user
            assignment.save()

            return redirect(
                "identity:user_edit",
                pk=user.pk,
            )

    else:
        form = UserDepartmentAssignmentForm(
            user=user,
        )

    return render(
        request,
        "identity/user_department_assignment_form.html",
        {
            "form": form,
            "user_object": user,
        },
    )


@login_required
@require_POST
def user_department_assignment_delete(
    request,
    pk,
    assignment_pk,
):
    require_user_management_permission(request.user)

    user = get_object_or_404(
        User,
        pk=pk,
    )

    assignment = get_object_or_404(
        UserDepartmentAssignment,
        pk=assignment_pk,
        user=user,
    )

    if request.method == "POST":
        assignment.delete()

    return redirect(
        "identity:user_edit",
        pk=user.pk,
    )    

@login_required
def user_permissions(request, pk):
    require_user_management_permission(request.user)

    user = get_object_or_404(
        User,
        pk=pk,
    )

    if request.method == "POST":

        form = UserPermissionForm(
            request.POST,
            user_object=user,
        )

        if form.is_valid():

            permissions = form.cleaned_data["permissions"]

            user.user_permissions.set(
                permissions
            )

            messages.success(
                request,
                "دسترسی‌های کاربر با موفقیت به‌روزرسانی شد.",
            )

            return redirect(
                "identity:user_permissions",
                pk=user.pk,
            )

    else:

        form = UserPermissionForm(
            user_object=user,
        )

    return render(
        request,
        "identity/user_permissions.html",
        {
            "form": form,
            "user_object": user,
        },
    )    