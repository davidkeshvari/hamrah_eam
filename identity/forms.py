from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import SetPasswordForm


User = get_user_model()


class UserCreateForm(forms.ModelForm):
    password1 = forms.CharField(
        label="رمز عبور",
        widget=forms.PasswordInput,
        min_length=8,
    )

    password2 = forms.CharField(
        label="تکرار رمز عبور",
        widget=forms.PasswordInput,
    )

    class Meta:
        model = User
        fields = [
            "username",
            "first_name",
            "last_name",
            "email",
            "employee_no",
            "is_active",
        ]

        labels = {
            "username": "نام کاربری",
            "first_name": "نام",
            "last_name": "نام خانوادگی",
            "email": "ایمیل",
            "employee_no": "شماره پرسنلی",
            "is_active": "کاربر فعال",
        }

    def clean(self):
        cleaned_data = super().clean()

        password1 = cleaned_data.get("password1")
        password2 = cleaned_data.get("password2")

        if password1 and password2 and password1 != password2:
            self.add_error(
                "password2",
                "رمز عبور و تکرار آن یکسان نیستند.",
            )

        return cleaned_data

    def save(self, commit=True):
        user = super().save(commit=False)

        user.set_password(
            self.cleaned_data["password1"]
        )

        if commit:
            user.save()

        return user


class UserUpdateForm(forms.ModelForm):

    class Meta:
        model = User
        fields = [
            "username",
            "first_name",
            "last_name",
            "email",
            "employee_no",
            "is_active",
        ]

        labels = {
            "username": "نام کاربری",
            "first_name": "نام",
            "last_name": "نام خانوادگی",
            "email": "ایمیل",
            "employee_no": "شماره پرسنلی",
            "is_active": "کاربر فعال",
        }


class UserPasswordChangeForm(SetPasswordForm):

    new_password1 = forms.CharField(
        label="رمز عبور جدید",
        widget=forms.PasswordInput,
        min_length=8,
    )

    new_password2 = forms.CharField(
        label="تکرار رمز عبور جدید",
        widget=forms.PasswordInput,
    )


from organization.models import Site, Department
from .models import UserSiteAccess, UserDepartmentAssignment


class UserSiteAccessForm(forms.ModelForm):

    class Meta:
        model = UserSiteAccess
        fields = [
            "site",
            "is_active",
        ]

        labels = {
            "site": "سایت",
            "is_active": "دسترسی فعال",
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["site"].queryset = (
            Site.objects
            .filter(is_active=True)
            .order_by("name")
        )

        self.user = user

    def clean(self):
        cleaned_data = super().clean()

        site = cleaned_data.get("site")

        if (
            site
            and self.user
            and UserSiteAccess.objects.filter(
                user=self.user,
                site=site,
            )
            .exclude(pk=self.instance.pk)
            .exists()
        ):
            raise forms.ValidationError(
                "این کاربر قبلاً برای این سایت دسترسی دارد."
            )

        return cleaned_data


class UserDepartmentAssignmentForm(forms.ModelForm):

    class Meta:
        model = UserDepartmentAssignment
        fields = [
            "department",
            "role",
            "is_primary",
            "is_active",
            "valid_from",
            "valid_until",
        ]

        labels = {
            "department": "واحد سازمانی",
            "role": "نقش",
            "is_primary": "واحد اصلی",
            "is_active": "عضویت فعال",
            "valid_from": "شروع اعتبار",
            "valid_until": "پایان اعتبار",
        }

        widgets = {
            "valid_from": forms.DateTimeInput(
                attrs={
                    "type": "datetime-local",
                }
            ),
            "valid_until": forms.DateTimeInput(
                attrs={
                    "type": "datetime-local",
                }
            ),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)

        self.user = user

        self.fields["department"].queryset = (
            Department.objects
            .filter(is_active=True)
            .select_related("site")
            .order_by("site__name", "name")
        )

    def clean(self):
        cleaned_data = super().clean()

        department = cleaned_data.get("department")
        is_active = cleaned_data.get("is_active", False)
        is_primary = cleaned_data.get("is_primary", False)

        if not department:
            return cleaned_data

        if is_active and self.user and not self.user.is_superuser:
            has_site_access = UserSiteAccess.objects.filter(
                user=self.user,
                site_id=department.site_id,
                is_active=True,
            ).exists()

            if not has_site_access:
                raise forms.ValidationError(
                    "کاربر ابتدا باید به سایت این واحد دسترسی فعال داشته باشد."
                )

        if is_active and is_primary and self.user:
            duplicate_primary = (
                UserDepartmentAssignment.objects.filter(
                    user=self.user,
                    department__site_id=department.site_id,
                    is_active=True,
                    is_primary=True,
                )
                .exclude(pk=self.instance.pk)
                .exists()
            )

            if duplicate_primary:
                raise forms.ValidationError(
                    "کاربر در این سایت از قبل یک واحد اصلی فعال دارد."
                )

        return cleaned_data

from django.contrib.auth.models import Permission


class UserPermissionForm(forms.Form):

    permissions = forms.ModelMultipleChoiceField(
        queryset=Permission.objects.none(),
        required=False,
        widget=forms.CheckboxSelectMultiple,
        label="دسترسی‌ها",
    )

    def __init__(self, *args, user_object=None, **kwargs):
        super().__init__(*args, **kwargs)

        self.user_object = user_object

        self.fields["permissions"].queryset = (
            Permission.objects
            .select_related("content_type")
            .order_by(
                "content_type__app_label",
                "content_type__model",
                "name",
            )
        )

        if user_object is not None and not self.is_bound:
            self.initial["permissions"] = (
                user_object.user_permissions.all()
            )        
