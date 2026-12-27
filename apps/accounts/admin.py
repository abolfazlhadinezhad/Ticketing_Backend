from django import forms
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.contrib.auth.forms import BaseUserCreationForm, UserChangeForm

from apps.audit.service import AuditedAdmin

from .models import Role, StudentProfile, SupporterProfile, User
from .provisioning import academic_name


class AdminCreationForm(BaseUserCreationForm):
    role = forms.ChoiceField(label="نقش", choices=[(Role.ADMIN, Role.ADMIN.label)], initial=Role.ADMIN)

    class Meta:
        model = User
        fields = ("login_name", "display_name", "role")


class AccountChangeForm(UserChangeForm):
    class Meta:
        model = User
        fields = "__all__"

    def clean(self):
        data = super().clean()
        role = data.get("role", self.instance.role)
        if data.get("is_superuser") and role != Role.ADMIN:
            self.add_error("is_superuser", "فقط مدیران می‌توانند دسترسی مدیر کل داشته باشند.")
        if role in {Role.STUDENT, Role.SUPPORTER}:
            first_name, last_name = academic_name(data.get("first_name", ""), data.get("last_name", ""))
            self.instance.display_name = f"{first_name} {last_name}"
        return data


@admin.register(User)
class UserAdmin(AuditedAdmin, DjangoUserAdmin):
    add_form = AdminCreationForm
    form = AccountChangeForm
    list_display = ("login_name", "display_name", "role", "is_active")
    list_filter = ("role", "is_active", "is_superuser")
    search_fields = ("login_name", "display_name", "first_name", "last_name")
    ordering = ("login_name",)
    readonly_fields = ("last_login", "date_joined", "is_staff")
    fieldsets = (
        (None, {"fields": ("login_name", "password")}),
        ("مشخصات", {"fields": ("first_name", "last_name", "display_name", "role", "is_active", "is_staff")}),
        ("مجوزها", {"fields": ("is_superuser", "groups", "user_permissions")}),
        ("تاریخ‌ها", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (None, {"fields": ("login_name", "display_name", "role", "password1", "password2")}),
    )

    def get_readonly_fields(self, request, obj=None):
        fields = super().get_readonly_fields(request, obj)
        if obj:
            fields += ("login_name", "role")
            if obj.role != Role.ADMIN:
                fields += ("is_superuser", "display_name")
        return fields

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return False


class ImportedProfileAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(StudentProfile)
class StudentProfileAdmin(ImportedProfileAdmin):
    list_display = ("student_number", "user")
    search_fields = ("student_number", "user__display_name")


@admin.register(SupporterProfile)
class SupporterProfileAdmin(ImportedProfileAdmin):
    list_display = ("supporter_code", "user")
    search_fields = ("supporter_code", "user__display_name")
