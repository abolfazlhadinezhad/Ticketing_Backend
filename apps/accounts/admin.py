from django import forms
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.contrib.auth.forms import BaseUserCreationForm, UserChangeForm

from .models import ProfessorProfile, Role, StudentProfile, User


class StaffCreationForm(BaseUserCreationForm):
    role = forms.ChoiceField(choices=[(Role.SUPPORTER, Role.SUPPORTER.label), (Role.ADMIN, Role.ADMIN.label)])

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
        if "role" in self.fields and role not in {Role.ADMIN, Role.SUPPORTER}:
            self.add_error("role", "Academic accounts are provisioned by import.")
        if data.get("is_superuser") and role != Role.ADMIN:
            self.add_error("is_superuser", "Only administrators can have superuser privileges.")
        return data


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    add_form = StaffCreationForm
    form = AccountChangeForm
    list_display = ("login_name", "display_name", "role", "is_active")
    list_filter = ("role", "is_active", "is_superuser")
    search_fields = ("login_name", "display_name")
    ordering = ("login_name",)
    readonly_fields = ("last_login", "date_joined", "is_staff")
    fieldsets = (
        (None, {"fields": ("login_name", "password")}),
        ("Identity", {"fields": ("display_name", "role", "is_active", "is_staff")}),
        ("Permissions", {"fields": ("is_superuser", "groups", "user_permissions")}),
        ("Dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (None, {"fields": ("login_name", "display_name", "role", "password1", "password2")}),
    )

    def get_readonly_fields(self, request, obj=None):
        fields = super().get_readonly_fields(request, obj)
        if obj:
            fields += ("login_name",)
            if obj.role in {Role.STUDENT, Role.PROFESSOR}:
                fields += ("role", "is_superuser")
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


@admin.register(ProfessorProfile)
class ProfessorProfileAdmin(ImportedProfileAdmin):
    list_display = ("professor_code", "user")
    search_fields = ("professor_code", "user__display_name")
