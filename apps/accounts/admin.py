from django import forms
from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin, UserAdmin as DjangoUserAdmin
from django.contrib.auth.forms import BaseUserCreationForm, UserChangeForm
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.html import format_html
from rest_framework_simplejwt.token_blacklist.admin import BlacklistedTokenAdmin, OutstandingTokenAdmin
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

from apps.audit.service import AuditedAdmin

from config.jalali import JalaliDates, jalali
from .identifiers import login_name_for
from .models import Role, StudentProfile, SupporterProfile, User
from .provisioning import academic_name


class PersianPermissions:
    def formfield_for_manytomany(self, db_field, request, **kwargs):
        field = super().formfield_for_manytomany(db_field, request, **kwargs)
        if field and db_field.name in {"permissions", "user_permissions"}:
            field.label_from_instance = self.permission_label
        return field

    @staticmethod
    def permission_label(permission):
        content = permission.content_type
        verb = permission.codename.partition("_")[0]
        action = {"view": "مشاهده", "add": "افزودن", "change": "ویرایش", "delete": "حذف"}.get(verb)
        if not action or not content.model_class():
            return permission.name
        name = {"faqvote": "رأی", "loginquota": "سهمیهٔ ورود"}.get(content.model, content.name)
        return f"{content.model_class()._meta.app_config.verbose_name} | {action} {name}"


admin.site.unregister(Group)


@admin.register(Group)
class LocalGroupAdmin(PersianPermissions, AuditedAdmin, GroupAdmin):
    pass


class AccountCreationForm(BaseUserCreationForm):
    role = forms.ChoiceField(label="نقش", choices=Role.choices, initial=Role.STUDENT)
    login_name = forms.CharField(
        label="شناسهٔ ورود", max_length=64,
        help_text="شمارهٔ دانشجویی ۱۰ رقمی، کد پشتیبان یا نام کاربری مدیر را وارد کنید.",
    )
    first_name = forms.CharField(label="نام", max_length=150)
    last_name = forms.CharField(label="نام خانوادگی", max_length=150)

    class Meta:
        model = User
        fields = ("role", "login_name", "first_name", "last_name")

    def clean(self):
        data = super().clean()
        if len(data.get("password1", "")) > 128:
            self.add_error("password1", "رمز عبور باید حداکثر ۱۲۸ نویسه باشد.")
        role, identifier = data.get("role"), data.get("login_name")
        if data.get("first_name") and data.get("last_name"):
            first, last = academic_name(data["first_name"], data["last_name"])
            self.instance.display_name = f"{first} {last}"
        if not role or not identifier:
            return data
        key = login_name_for(role, identifier)
        if not key:
            self.add_error("login_name", "شناسه با قالب نقش انتخاب‌شده سازگار نیست.")
            return data
        self.code = key.split(":")[-1]
        if (User.objects.filter(login_name=key).exists()
                or role == Role.STUDENT and StudentProfile.objects.filter(student_number=self.code).exists()
                or role == Role.SUPPORTER and SupporterProfile.objects.filter(supporter_code=self.code).exists()):
            self.add_error("login_name", "این شناسه قبلاً ثبت شده است.")
        return data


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
class UserAdmin(JalaliDates, PersianPermissions, AuditedAdmin, DjangoUserAdmin):
    add_form = AccountCreationForm
    form = AccountChangeForm
    list_display = ("login_name", "display_name", "role", "is_active")
    list_filter = ("role", "is_active", "is_superuser")
    search_fields = ("login_name", "display_name", "first_name", "last_name")
    ordering = ("login_name",)
    readonly_fields = ("jalali_last_login", "jalali_date_joined", "is_staff", "password_link")
    fieldsets = (
        (None, {"fields": ("login_name", "password_link")}),
        ("مشخصات", {"fields": ("first_name", "last_name", "display_name", "role", "is_active", "is_staff")}),
        ("مجوزها", {"fields": ("is_superuser", "groups", "user_permissions")}),
        ("تاریخ‌ها", {"fields": ("jalali_last_login", "jalali_date_joined")}),
    )
    add_fieldsets = (
        (None, {"fields": ("role", "login_name", "first_name", "last_name", "password1", "password2")}),
    )

    @admin.display(description="رمز عبور")
    def password_link(self, obj):
        return format_html('<a href="{}">تغییر رمز عبور</a>', reverse("admin:auth_user_password_change", args=[obj.pk]))

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if not change:
            if obj.role == Role.STUDENT:
                StudentProfile.objects.create(user=obj, student_number=form.code)
            elif obj.role == Role.SUPPORTER:
                SupporterProfile.objects.create(user=obj, supporter_code=form.code)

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


class ProfileAdmin(AuditedAdmin, admin.ModelAdmin):
    def has_add_permission(self, request):
        return request.user.is_superuser

    def add_view(self, request, form_url="", extra_context=None):
        if not self.has_add_permission(request):
            raise PermissionDenied
        return redirect(f"{reverse('admin:accounts_user_add')}?role={self.role}")

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(StudentProfile)
class StudentProfileAdmin(ProfileAdmin):
    role = Role.STUDENT
    list_display = ("student_number", "user")
    search_fields = ("student_number", "user__display_name")


@admin.register(SupporterProfile)
class SupporterProfileAdmin(ProfileAdmin):
    role = Role.SUPPORTER
    readonly_fields = ("user", "supporter_code")

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    list_display = ("supporter_code", "user")
    search_fields = ("supporter_code", "user__display_name")


admin.site.unregister([OutstandingToken, BlacklistedToken])


@admin.register(OutstandingToken)
class IssuedTokenAdmin(OutstandingTokenAdmin):
    list_display = ("identifier", "account", "issued", "expiry")
    fields = list_display
    search_fields = ("user__display_name", "user__login_name", "jti")

    def get_readonly_fields(self, request, obj=None):
        return self.fields

    @admin.display(description="شناسهٔ توکن", ordering="jti")
    def identifier(self, obj):
        return obj.jti

    @admin.display(description="کاربر", ordering="user")
    def account(self, obj):
        return obj.user

    @admin.display(description="زمان ایجاد", ordering="created_at")
    def issued(self, obj):
        return jalali(obj.created_at)

    @admin.display(description="زمان انقضا", ordering="expires_at")
    def expiry(self, obj):
        return jalali(obj.expires_at)


@admin.register(BlacklistedToken)
class RevokedTokenAdmin(AuditedAdmin, BlacklistedTokenAdmin):
    list_display = ("token_jti", "token_user", "token_created_at", "token_expires_at", "revoked")
    autocomplete_fields = ("token",)

    @admin.display(description="زمان ایجاد", ordering="token__created_at")
    def token_created_at(self, obj):
        return jalali(obj.token.created_at)

    @admin.display(description="زمان انقضا", ordering="token__expires_at")
    def token_expires_at(self, obj):
        return jalali(obj.token.expires_at)

    @admin.display(description="زمان ابطال", ordering="blacklisted_at")
    def revoked(self, obj):
        return jalali(obj.blacklisted_at)

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "token":
            kwargs["label"] = "توکن"
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
