
from django import forms
from django.contrib.auth import get_user_model
from django.db.models import Q
from django.utils import timezone

from assets.models import Equipment, FunctionalLocation
from identity.models import UserDepartmentAssignment
from organization.models import Site, Department
from work_orders.models import WorkOrder


User = get_user_model()


class WorkOrderCreateForm(forms.ModelForm):

    class Meta:
        model = WorkOrder

        fields = [
            "site",
            "equipment",
            "functional_location",
            "title",
            "description",
            "work_type",
            "priority",
            "planned_start",
            "planned_end",
            "execution_department",
            "maintenance_supervisor",
            "final_approver",
        ]

        labels = {
            "site": "سایت",
            "equipment": "تجهیز",
            "functional_location": "موقعیت عملیاتی",
            "title": "عنوان دستورکار",
            "description": "شرح دستورکار",
            "work_type": "نوع کار",
            "priority": "اولویت",
            "planned_start": "شروع برنامه‌ریزی‌شده",
            "planned_end": "پایان برنامه‌ریزی‌شده",
            "execution_department": "واحد مجری",
            "maintenance_supervisor": "سرپرست تعمیرات",
            "final_approver": "تأییدکننده نهایی گزارش تعمیرات",
        }

        widgets = {
            "site": forms.Select(attrs={
                "class": "eam-form-control",
            }),
            "equipment": forms.Select(attrs={
                "class": "eam-form-control",
            }),
            "functional_location": forms.Select(attrs={
                "class": "eam-form-control",
            }),
            "title": forms.TextInput(attrs={
                "class": "eam-form-control",
                "placeholder": "عنوان دستورکار را وارد کنید",
            }),
            "description": forms.Textarea(attrs={
                "class": "eam-form-control",
                "rows": 4,
            }),
            "work_type": forms.Select(attrs={
                "class": "eam-form-control",
            }),
            "priority": forms.Select(attrs={
                "class": "eam-form-control",
            }),
            "planned_start": forms.DateTimeInput(
                format="%Y-%m-%dT%H:%M",
                attrs={
                    "class": "eam-form-control",
                    "type": "datetime-local",
                },
            ),
            "planned_end": forms.DateTimeInput(
                format="%Y-%m-%dT%H:%M",
                attrs={
                    "class": "eam-form-control",
                    "type": "datetime-local",
                },
            ),
            "execution_department": forms.Select(attrs={
                "class": "eam-form-control",
            }),
            "maintenance_supervisor": forms.Select(attrs={
                "class": "eam-form-control",
            }),
            "final_approver": forms.Select(attrs={
                "class": "eam-form-control",
            }),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)

        if user is None or not user.is_authenticated:
            raise ValueError(
                "برای ساخت فرم دستورکار، کاربر معتبر الزامی است."
            )

        now = timezone.now()

        # -------------------------------------------------
        # 1. سایت‌های مجاز کاربر
        # -------------------------------------------------

        if user.is_superuser:
            site_queryset = Site.objects.filter(
                is_active=True
            )
        else:
            site_queryset = Site.objects.filter(
                is_active=True,
                user_accesses__user=user,
                user_accesses__is_active=True,
            ).distinct()

        self.fields["site"].queryset = site_queryset

        # -------------------------------------------------
        # 2. مقدار سایت انتخاب‌شده
        # -------------------------------------------------

        site_id = None

        if self.is_bound:
            site_id = self.data.get(
                self.add_prefix("site")
            )
        elif self.instance and self.instance.site_id:
            site_id = self.instance.site_id

        selected_site = None

        if site_id:
            try:
                selected_site = site_queryset.get(pk=site_id)
            except (Site.DoesNotExist, ValueError, TypeError):
                selected_site = None

        # -------------------------------------------------
        # 3. فیلتر تجهیزات و موقعیت عملیاتی
        # -------------------------------------------------

        self.fields["equipment"].queryset = (
            Equipment.objects.none()
        )

        self.fields["functional_location"].queryset = (
            FunctionalLocation.objects.none()
        )

        # -------------------------------------------------
        # 4. فیلتر واحدهای مجری
        # -------------------------------------------------

        self.fields["execution_department"].queryset = (
            Department.objects.none()
        )
        self.fields["execution_department"].required = True
        # -------------------------------------------------
        # 5. فیلتر سرپرستان تعمیرات
        # -------------------------------------------------

        self.fields["maintenance_supervisor"].queryset = (
            User.objects.none()
        )

        # -------------------------------------------------
        # 6. فیلتر تأییدکنندگان نهایی
        # -------------------------------------------------

        self.fields["final_approver"].queryset = (
            User.objects.none()
        )

        self.fields["final_approver"].required = False

        selected_department_id = None

        if self.is_bound:
            selected_department_id = self.data.get(
                self.add_prefix("execution_department")
            )
        elif self.instance and self.instance.execution_department_id:
            selected_department_id = (
                self.instance.execution_department_id
            )

        selected_department = None

        if selected_site:

            # تجهیزات سایت
            self.fields["equipment"].queryset = (
                Equipment.objects.filter(
                    site=selected_site,
                    is_active=True,
                ).select_related(
                    "functional_location",
                )
            )

            # موقعیت‌های عملیاتی سایت
            self.fields["functional_location"].queryset = (
                FunctionalLocation.objects.filter(
                    site=selected_site,
                    is_active=True,
                )
            )

            # واحدهای فعال همان سایت
            self.fields["execution_department"].queryset = (
                Department.objects.filter(
                    site=selected_site,
                    site__is_active=True,
                    is_active=True,
                ).order_by("code")
            )

            # مدیران و سرپرستان واجد شرایط همان سایت
            eligible_final_approver_ids = (
                UserDepartmentAssignment.objects
                .filter(
                    department__site=selected_site,
                    department__is_active=True,
                    department__site__is_active=True,
                    role__in=[
                        UserDepartmentAssignment.Role.MANAGER,
                        UserDepartmentAssignment.Role.SUPERVISOR,
                    ],
                    is_active=True,
                    valid_from__lte=now,
                )
                .filter(
                    Q(valid_until__isnull=True)
                    | Q(valid_until__gte=now)
                )
                .values_list("user_id", flat=True)
                .distinct()
            )

            self.fields["final_approver"].queryset = (
                User.objects.filter(
                    pk__in=eligible_final_approver_ids,
                    is_active=True,
                ).order_by("username")
            )

            # بررسی واحد مجری انتخاب‌شده
            if selected_department_id:
                try:
                    selected_department = (
                        self.fields["execution_department"]
                        .queryset.get(pk=selected_department_id)
                    )
                except (
                    Department.DoesNotExist,
                    ValueError,
                    TypeError,
                ):
                    selected_department = None

            if selected_department:

                # سرپرستان فعال و معتبر واحد مجری
                eligible_supervisor_ids = (
                    UserDepartmentAssignment.objects
                    .filter(
                        department=selected_department,
                        role=UserDepartmentAssignment.Role.SUPERVISOR,
                        is_active=True,
                        valid_from__lte=now,
                    )
                    .filter(
                        Q(valid_until__isnull=True)
                        | Q(valid_until__gte=now)
                    )
                    .values_list("user_id", flat=True)
                    .distinct()
                )

                self.fields["maintenance_supervisor"].queryset = (
                    User.objects.filter(
                        pk__in=eligible_supervisor_ids,
                        is_active=True,
                    ).order_by("username")
                )

                # انتخاب خودکار فقط وقتی دقیقاً یک سرپرست وجود دارد
                supervisors = list(
                    self.fields[
                        "maintenance_supervisor"
                    ].queryset
                )

                if len(supervisors) == 1:
                    self.fields[
                        "maintenance_supervisor"
                    ].initial = supervisors[0].pk

    def clean(self):
        cleaned_data = super().clean()

        site = cleaned_data.get("site")
        equipment = cleaned_data.get("equipment")
        functional_location = cleaned_data.get(
            "functional_location"
        )

        execution_department = cleaned_data.get(
            "execution_department"
        )

        maintenance_supervisor = cleaned_data.get(
            "maintenance_supervisor"
        )

        # -------------------------------------------------
        # 1. اعتبارسنجی تجهیز و موقعیت عملیاتی
        # -------------------------------------------------

        if site and equipment:
            if equipment.site_id != site.id:
                self.add_error(
                    "equipment",
                    "تجهیز انتخاب‌شده متعلق به سایت انتخابی نیست.",
                )
            else:
                cleaned_data["functional_location"] = (
                    equipment.functional_location
                )

        if site and functional_location:
            if functional_location.site_id != site.id:
                self.add_error(
                    "functional_location",
                    "موقعیت عملیاتی متعلق به سایت انتخابی نیست.",
                )

        # -------------------------------------------------
        # 2. اعتبارسنجی واحد مجری
        # -------------------------------------------------

        if execution_department and site:
            if execution_department.site_id != site.id:
                self.add_error(
                    "execution_department",
                    "واحد مجری باید متعلق به سایت دستورکار باشد.",
                )

        # -------------------------------------------------
        # 3. انتخاب و اعتبارسنجی سرپرست
        # -------------------------------------------------

        if execution_department:

            supervisors = list(
                self.fields[
                    "maintenance_supervisor"
                ].queryset
            )

            if maintenance_supervisor is None:

                if len(supervisors) == 1:
                    maintenance_supervisor = supervisors[0]
                    cleaned_data["maintenance_supervisor"] = (
                        maintenance_supervisor
                    )

                elif len(supervisors) == 0:
                    self.add_error(
                        "maintenance_supervisor",
                        "برای واحد مجری انتخاب‌شده سرپرست فعال و معتبر وجود ندارد.",
                    )

                else:
                    self.add_error(
                        "maintenance_supervisor",
                        "برای این واحد چند سرپرست وجود دارد؛ انتخاب سرپرست الزامی است.",
                    )

        return cleaned_data
