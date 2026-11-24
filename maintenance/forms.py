from django import forms

from taxonomy.models import TaxonomyCode
from .models import (
    WorkOrderTaskExecutionReport,
    WorkOrderTaskLaborEntry,
    WorkOrderTaskMaterialEntry,
    WorkOrderTaskToolEntry,
    WorkOrderTaskExternalServiceEntry,
)
class WorkOrderTaskExecutionReportForm(forms.ModelForm):
    class Meta:
        model = WorkOrderTaskExecutionReport
        fields = [
            "work_performed",
            "findings",
            "failure_mode",
            "failure_mechanism",
            "failure_cause",
            "failure_effect",
            "maintenance_action",
            "equipment_condition_after",
        ]

        widgets = {
            "work_performed": forms.Textarea(
                attrs={
                    "rows": 5,
                    "placeholder": "شرح اقدامات انجام‌شده را وارد کنید...",
                }
            ),
            "findings": forms.Textarea(
                attrs={
                    "rows": 4,
                    "placeholder": "یافته‌ها و مشاهدات...",
                }
            ),
            "equipment_condition_after": forms.Select(
                choices=[
                    ("", "---------"),
                    ("OPERATIONAL", "قابل بهره‌برداری"),
                    ("LIMITED", "قابل بهره‌برداری با محدودیت"),
                    ("OUT_OF_SERVICE", "خارج از سرویس"),
                    ("MONITORING_REQUIRED", "نیازمند پایش"),
                ]
            ),
        }

        labels = {
            "work_performed": "شرح کار انجام‌شده",
            "findings": "یافته‌ها و مشاهدات",
            "failure_mode": "حالت خرابی",
            "failure_mechanism": "مکانیزم خرابی",
            "failure_cause": "علت خرابی",
            "failure_effect": "اثر خرابی",
            "maintenance_action": "اقدام تعمیراتی",
            "equipment_condition_after": "وضعیت تجهیز پس از تعمیر",
        }

        error_messages = {
            "work_performed": {
                "required": "این فیلد الزامی است.",
            },
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        taxonomy_queryset = (
            TaxonomyCode.objects
            .filter(is_active=True)
            .order_by("code")
        )

        self.fields["failure_mode"].queryset = taxonomy_queryset.filter(
            taxonomy_type=TaxonomyCode.TaxonomyType.FAILURE_MODE,
        )

        self.fields["failure_mechanism"].queryset = taxonomy_queryset.filter(
            taxonomy_type=TaxonomyCode.TaxonomyType.FAILURE_MECHANISM,
        )

        self.fields["failure_cause"].queryset = taxonomy_queryset.filter(
            taxonomy_type=TaxonomyCode.TaxonomyType.FAILURE_CAUSE,
        )

        self.fields["failure_effect"].queryset = taxonomy_queryset.filter(
            taxonomy_type=TaxonomyCode.TaxonomyType.FAILURE_EFFECT,
        )

        self.fields["maintenance_action"].queryset = taxonomy_queryset.filter(
            taxonomy_type=TaxonomyCode.TaxonomyType.FAILURE_ACTION,
        )



class WorkOrderTaskLaborEntryForm(forms.ModelForm):
    class Meta:
        model = WorkOrderTaskLaborEntry
        fields = [
            "start_time",
            "end_time",
            "hours",
            "hourly_rate",
            "description",
        ]

        widgets = {
            "start_time": forms.DateTimeInput(
                attrs={
                    "type": "datetime-local",
                }
            ),
            "end_time": forms.DateTimeInput(
                attrs={
                    "type": "datetime-local",
                }
            ),
            "hours": forms.NumberInput(
                attrs={
                    "step": "0.01",
                    "min": "0",
                }
            ),
            "hourly_rate": forms.NumberInput(
                attrs={
                    "step": "0.01",
                    "min": "0",
                }
            ),
            "description": forms.Textarea(
                attrs={
                    "rows": 4,
                }
            ),
        }

        labels = {
            "start_time": "شروع کار",
            "end_time": "پایان کار",
            "hours": "مدت کار (ساعت)",
            "hourly_rate": "نرخ ساعتی",
            "description": "توضیحات",
        }

        error_messages = {
            "hours": {
                "invalid": "مدت کار معتبر نیست.",
            },
            "hourly_rate": {
                "invalid": "نرخ ساعتی معتبر نیست.",
            },
        }        


class WorkOrderTaskMaterialEntryForm(forms.ModelForm):
    class Meta:
        model = WorkOrderTaskMaterialEntry
        fields = [
            "material_code",
            "material_name",
            "quantity",
            "unit",
            "unit_cost",
            "description",
        ]

        widgets = {
            "material_code": forms.TextInput(
                attrs={
                    "placeholder": "مثلاً MAT-001",
                }
            ),
            "material_name": forms.TextInput(
                attrs={
                    "placeholder": "نام ماده یا قطعه",
                }
            ),
            "quantity": forms.NumberInput(
                attrs={
                    "step": "0.001",
                    "min": "0",
                }
            ),
            "unit": forms.TextInput(
                attrs={
                    "placeholder": "عدد، کیلوگرم، متر و ...",
                }
            ),
            "unit_cost": forms.NumberInput(
                attrs={
                    "step": "0.01",
                    "min": "0",
                }
            ),
            "description": forms.Textarea(
                attrs={
                    "rows": 4,
                }
            ),
        }

        labels = {
            "material_code": "کد ماده / قطعه",
            "material_name": "نام ماده / قطعه",
            "quantity": "مقدار",
            "unit": "واحد",
            "unit_cost": "قیمت واحد",
            "description": "توضیحات",
        }

        error_messages = {
            "quantity": {
                "invalid": "مقدار معتبر نیست.",
            },
            "unit_cost": {
                "invalid": "قیمت واحد معتبر نیست.",
            },
        }


class WorkOrderTaskToolEntryForm(forms.ModelForm):
    class Meta:
        model = WorkOrderTaskToolEntry
        fields = [
            "tool_code",
            "tool_name",
            "quantity",
            "unit",
            "description",
        ]
        widgets = {
            "tool_code": forms.TextInput(
                attrs={"placeholder": "مثلاً TOOL-001"}
            ),
            "tool_name": forms.TextInput(
                attrs={"placeholder": "نام ابزار"}
            ),
            "quantity": forms.NumberInput(
                attrs={"step": "0.01", "min": "0"}
            ),
            "unit": forms.TextInput(
                attrs={"placeholder": "عدد، ست، دستگاه و ..."}
            ),
            "description": forms.Textarea(
                attrs={"rows": 4}
            ),
        }
        labels = {
            "tool_code": "کد ابزار",
            "tool_name": "نام ابزار",
            "quantity": "تعداد",
            "unit": "واحد",
            "description": "توضیحات",
        }
        error_messages = {
            "quantity": {
                "invalid": "تعداد معتبر نیست.",
            },
        }        


class WorkOrderTaskExternalServiceEntryForm(forms.ModelForm):
    class Meta:
        model = WorkOrderTaskExternalServiceEntry
        fields = [
            "service_provider",
            "service_description",
            "quantity",
            "unit",
            "unit_cost",
            "reference_number",
            "description",
        ]
        widgets = {
            "service_provider": forms.TextInput(
                attrs={"placeholder": "مثلاً شرکت تعمیرات آریا"}
            ),
            "service_description": forms.Textarea(
                attrs={"rows": 3}
            ),
            "quantity": forms.NumberInput(
                attrs={"step": "0.01", "min": "0"}
            ),
            "unit": forms.TextInput(
                attrs={"placeholder": "خدمت، ساعت، دستگاه و ..."}
            ),
            "unit_cost": forms.NumberInput(
                attrs={"step": "0.01", "min": "0"}
            ),
            "reference_number": forms.TextInput(
                attrs={"placeholder": "شماره قرارداد، فاکتور یا ارجاع"}
            ),
            "description": forms.Textarea(
                attrs={"rows": 4}
            ),
        }
        labels = {
            "service_provider": "ارائه‌دهنده خدمت",
            "service_description": "شرح خدمت",
            "quantity": "مقدار",
            "unit": "واحد",
            "unit_cost": "هزینه واحد",
            "reference_number": "شماره مرجع",
            "description": "توضیحات",
        }
        error_messages = {
            "quantity": {
                "invalid": "مقدار خدمت معتبر نیست.",
            },
            "unit_cost": {
                "invalid": "هزینه واحد معتبر نیست.",
            },
        }


