from django import forms

from .models import PMPlanVersion


class PMPlanCreateForm(forms.Form):
    site = forms.ModelChoiceField(
        queryset=PMPlanVersion._meta.get_field("pm_plan").remote_field.model._meta.get_field("site").remote_field.model.objects.all(),
        label="Site",
    )

    code = forms.CharField(
        max_length=100,
        label="PM Plan Code",
    )

    name = forms.CharField(
        max_length=255,
        label="PM Plan Name",
    )

    name_en = forms.CharField(
        max_length=255,
        required=False,
        label="English Name",
    )

    job_plan_revision = forms.ModelChoiceField(
        queryset=PMPlanVersion._meta.get_field(
            "job_plan_revision"
        ).remote_field.model.objects.filter(status="APPROVED"),
        label="Job Plan Revision",
    )

    frequency_value = forms.IntegerField(
        min_value=1,
        label="Frequency Value",
    )

    frequency_unit = forms.ChoiceField(
        choices=PMPlanVersion.FrequencyUnit.choices,
        label="Frequency Unit",
    )

    start_date = forms.DateField(
        widget=forms.DateInput(attrs={"type": "date"}),
        label="Start Date",
    )

    equipment = forms.ModelChoiceField(
        queryset=PMPlanVersion._meta.get_field(
            "equipment"
        ).remote_field.model.objects.filter(is_active=True),
        required=False,
        label="Equipment",
    )

    functional_location = forms.ModelChoiceField(
        queryset=PMPlanVersion._meta.get_field(
            "functional_location"
        ).remote_field.model.objects.filter(is_active=True),
        required=False,
        label="Functional Location",
    )

    schedule_method = forms.ChoiceField(
        choices=PMPlanVersion.ScheduleMethod.choices,
        initial=PMPlanVersion.ScheduleMethod.FIXED,
        label="Schedule Method",
    )

    target_scope = forms.ChoiceField(
        choices=PMPlanVersion.TargetScope.choices,
        initial=PMPlanVersion.TargetScope.EXACT,
        label="Target Scope",
    )

    lead_time_days = forms.IntegerField(
        min_value=0,
        initial=0,
        label="Lead Time Days",
    )

    plan_description = forms.CharField(
        required=False,
        widget=forms.Textarea,
        label="Plan Description",
    )

    version_description = forms.CharField(
        required=False,
        widget=forms.Textarea,
        label="Version Description",
    )


    job_plan_revision = forms.ModelChoiceField(
        queryset=PMPlanVersion._meta.get_field(
            "job_plan_revision"
        ).remote_field.model.objects.filter(status="APPROVED"),
        label="Job Plan Revision",
    )

    frequency_value = forms.IntegerField(
        min_value=1,
        label="Frequency Value",
    )

    frequency_unit = forms.ChoiceField(
        choices=PMPlanVersion.FrequencyUnit.choices,
        label="Frequency Unit",
    )

    start_date = forms.DateField(
        widget=forms.DateInput(attrs={"type": "date"}),
        label="Start Date",
    )

    equipment = forms.ModelChoiceField(
        queryset=PMPlanVersion._meta.get_field(
            "equipment"
        ).remote_field.model.objects.filter(is_active=True),
        required=False,
        label="Equipment",
    )

    functional_location = forms.ModelChoiceField(
        queryset=PMPlanVersion._meta.get_field(
            "functional_location"
        ).remote_field.model.objects.filter(is_active=True),
        required=False,
        label="Functional Location",
    )

    schedule_method = forms.ChoiceField(
        choices=PMPlanVersion.ScheduleMethod.choices,
        initial=PMPlanVersion.ScheduleMethod.FIXED,
        label="Schedule Method",
    )

    target_scope = forms.ChoiceField(
        choices=PMPlanVersion.TargetScope.choices,
        initial=PMPlanVersion.TargetScope.EXACT,
        label="Target Scope",
    )

    lead_time_days = forms.IntegerField(
        min_value=0,
        initial=0,
        label="Lead Time Days",
    )

    description = forms.CharField(
        required=False,
        widget=forms.Textarea,
        label="Version Description",
    )    

class PMPlanVersionCreateForm(forms.Form):
    job_plan_revision = forms.ModelChoiceField(
        queryset=PMPlanVersion._meta.get_field(
            "job_plan_revision"
        ).remote_field.model.objects.filter(status="APPROVED"),
        label="Job Plan Revision",
    )

    frequency_value = forms.IntegerField(
        min_value=1,
        label="Frequency Value",
    )

    frequency_unit = forms.ChoiceField(
        choices=PMPlanVersion.FrequencyUnit.choices,
        label="Frequency Unit",
    )

    start_date = forms.DateField(
        widget=forms.DateInput(attrs={"type": "date"}),
        label="Start Date",
    )

    equipment = forms.ModelChoiceField(
        queryset=PMPlanVersion._meta.get_field(
            "equipment"
        ).remote_field.model.objects.filter(is_active=True),
        required=False,
        label="Equipment",
    )

    functional_location = forms.ModelChoiceField(
        queryset=PMPlanVersion._meta.get_field(
            "functional_location"
        ).remote_field.model.objects.filter(is_active=True),
        required=False,
        label="Functional Location",
    )

    schedule_method = forms.ChoiceField(
        choices=PMPlanVersion.ScheduleMethod.choices,
        initial=PMPlanVersion.ScheduleMethod.FIXED,
        label="Schedule Method",
    )

    target_scope = forms.ChoiceField(
        choices=PMPlanVersion.TargetScope.choices,
        initial=PMPlanVersion.TargetScope.EXACT,
        label="Target Scope",
    )

    lead_time_days = forms.IntegerField(
        min_value=0,
        initial=0,
        label="Lead Time Days",
    )

    description = forms.CharField(
        required=False,
        widget=forms.Textarea,
        label="Version Description",
    )    