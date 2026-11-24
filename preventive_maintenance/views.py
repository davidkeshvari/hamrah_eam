from django.shortcuts import get_object_or_404, redirect, render

from .models import PMPlan
from .forms import PMPlanCreateForm, PMPlanVersionCreateForm
from django.core.exceptions import ValidationError
from .services import (
    activate_pm_plan_version,
    create_pm_plan_with_first_version,
    create_pm_plan_version,
    put_pm_plan_version_on_hold,
    resume_pm_plan_version,
    get_active_pm_schedule_statuses,
)


def pm_plan_detail(request, pk):
    pm_plan = get_object_or_404(
        PMPlan.objects.select_related("site"),
        pk=pk,
    )

    versions = (
        pm_plan.versions
        .select_related("job_plan_revision")
        .order_by("-version_number")
    )

    context = {
        "pm_plan": pm_plan,
        "versions": versions,
    }

    return render(
        request,
        "preventive_maintenance/pm_plan_detail.html",
        context,
    )


def pm_plan_list(request):
    schedule_filter = request.GET.get(
        "schedule",
        "ALL",
    ).upper()

    pm_plans = list(
        PMPlan.objects
        .select_related("site")
        .order_by("code")
    )

    schedule_statuses = get_active_pm_schedule_statuses()

    schedule_by_plan_id = {
        item["pm_plan"].id: item
        for item in schedule_statuses
    }

    # Attach schedule information to each PM Plan
    for pm_plan in pm_plans:
        pm_plan.schedule = schedule_by_plan_id.get(pm_plan.id)

    # Count ACTIVE PMs by schedule status
    schedule_counts = {
        "UPCOMING": 0,
        "DUE": 0,
        "OVERDUE": 0,
    }

    for item in schedule_statuses:
        schedule_counts[item["status"]] += 1

    # Apply schedule filter
    if schedule_filter in {
        "UPCOMING",
        "DUE",
        "OVERDUE",
    }:
        pm_plans = [
            pm_plan
            for pm_plan in pm_plans
            if (
                pm_plan.schedule
                and pm_plan.schedule["status"]
                == schedule_filter
            )
        ]

    context = {
        "pm_plans": pm_plans,
        "schedule_statuses": schedule_statuses,
        "schedule_filter": schedule_filter,
        "schedule_counts": schedule_counts,
    }

    return render(
        request,
        "preventive_maintenance/pm_plan_list.html",
        context,
    )

def pm_plan_create(request):
    if request.method == "POST":
        form = PMPlanCreateForm(request.POST)

        if form.is_valid():
            create_pm_plan_with_first_version(
                site=form.cleaned_data["site"],
                code=form.cleaned_data["code"],
                name=form.cleaned_data["name"],
                name_en=form.cleaned_data["name_en"],
                job_plan_revision=form.cleaned_data["job_plan_revision"],
                frequency_value=form.cleaned_data["frequency_value"],
                frequency_unit=form.cleaned_data["frequency_unit"],
                start_date=form.cleaned_data["start_date"],
                equipment=form.cleaned_data["equipment"],
                functional_location=form.cleaned_data["functional_location"],
                schedule_method=form.cleaned_data["schedule_method"],
                target_scope=form.cleaned_data["target_scope"],
                lead_time_days=form.cleaned_data["lead_time_days"],
                plan_description=form.cleaned_data["plan_description"],
                version_description=form.cleaned_data["version_description"],
            )

            return redirect("preventive_maintenance:pm_plan_list")

    else:
        form = PMPlanCreateForm()

    return render(
        request,
        "preventive_maintenance/pm_plan_form.html",
        {"form": form},
    )

def pm_plan_version_create(request, pk):
    pm_plan = get_object_or_404(PMPlan, pk=pk)

    if request.method == "POST":
        form = PMPlanVersionCreateForm(request.POST)

        if form.is_valid():
            try:
                create_pm_plan_version(
                    pm_plan=pm_plan,
                    job_plan_revision=form.cleaned_data["job_plan_revision"],
                    frequency_value=form.cleaned_data["frequency_value"],
                    frequency_unit=form.cleaned_data["frequency_unit"],
                    start_date=form.cleaned_data["start_date"],
                    equipment=form.cleaned_data["equipment"],
                    functional_location=form.cleaned_data["functional_location"],
                    schedule_method=form.cleaned_data["schedule_method"],
                    target_scope=form.cleaned_data["target_scope"],
                    lead_time_days=form.cleaned_data["lead_time_days"],
                    description=form.cleaned_data["description"],
                )

                return redirect(
                    "preventive_maintenance:pm_plan_detail",
                    pk=pm_plan.pk,
                )

            except ValidationError as exc:
                if hasattr(exc, "message_dict"):
                    for field_name, messages in exc.message_dict.items():
                        if field_name in form.fields:
                            form.add_error(field_name, messages)
                        else:
                            form.add_error(None, messages)
                else:
                    form.add_error(None, exc)

    else:
        form = PMPlanVersionCreateForm()

    return render(
        request,
        "preventive_maintenance/pm_plan_version_form.html",
        {
            "form": form,
            "pm_plan": pm_plan,
        },
    )    

def pm_plan_version_activate(request, pk, version_pk):
    pm_plan = get_object_or_404(PMPlan, pk=pk)

    version = get_object_or_404(
        pm_plan.versions,
        pk=version_pk,
    )

    if request.method == "POST":
        try:
            activate_pm_plan_version(
                pm_plan_version=version,
            )

            return redirect(
                "preventive_maintenance:pm_plan_detail",
                pk=pm_plan.pk,
            )

        except ValidationError as exc:
            if hasattr(exc, "message_dict"):
                activation_errors = []

                for field_name, field_messages in exc.message_dict.items():
                    activation_errors.extend(field_messages)

            else:
                activation_errors = [str(exc)]

            versions = (
                pm_plan.versions
                .select_related("job_plan_revision")
                .order_by("-version_number")
            )

            return render(
                request,
                "preventive_maintenance/pm_plan_detail.html",
                {
                    "pm_plan": pm_plan,
                    "versions": versions,
                    "activation_errors": activation_errors,
                },
            )

    return redirect(
        "preventive_maintenance:pm_plan_detail",
        pk=pm_plan.pk,
    )

def pm_plan_version_on_hold(request, pk, version_pk):
    pm_plan = get_object_or_404(PMPlan, pk=pk)

    version = get_object_or_404(
        pm_plan.versions,
        pk=version_pk,
    )

    if request.method == "POST":
        try:
            put_pm_plan_version_on_hold(
                pm_plan_version=version,
            )

            return redirect(
                "preventive_maintenance:pm_plan_detail",
                pk=pm_plan.pk,
            )

        except ValidationError as exc:
            if hasattr(exc, "message_dict"):
                activation_errors = []

                for field_name, field_messages in exc.message_dict.items():
                    activation_errors.extend(field_messages)
            else:
                activation_errors = [str(exc)]

            versions = (
                pm_plan.versions
                .select_related("job_plan_revision")
                .order_by("-version_number")
            )

            return render(
                request,
                "preventive_maintenance/pm_plan_detail.html",
                {
                    "pm_plan": pm_plan,
                    "versions": versions,
                    "activation_errors": activation_errors,
                },
            )

    return redirect(
        "preventive_maintenance:pm_plan_detail",
        pk=pm_plan.pk,
    )




def pm_plan_version_resume(request, pk, version_pk):
    pm_plan = get_object_or_404(PMPlan, pk=pk)

    version = get_object_or_404(
        pm_plan.versions,
        pk=version_pk,
    )

    if request.method == "POST":
        try:
            resume_pm_plan_version(
                pm_plan_version=version,
            )

            return redirect(
                "preventive_maintenance:pm_plan_detail",
                pk=pm_plan.pk,
            )

        except ValidationError as exc:
            if hasattr(exc, "message_dict"):
                activation_errors = []

                for field_name, field_messages in exc.message_dict.items():
                    activation_errors.extend(field_messages)
            else:
                activation_errors = [str(exc)]

            versions = (
                pm_plan.versions
                .select_related("job_plan_revision")
                .order_by("-version_number")
            )

            return render(
                request,
                "preventive_maintenance/pm_plan_detail.html",
                {
                    "pm_plan": pm_plan,
                    "versions": versions,
                    "activation_errors": activation_errors,
                },
            )

    return redirect(
        "preventive_maintenance:pm_plan_detail",
        pk=pm_plan.pk,
    )    