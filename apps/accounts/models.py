from uuid import uuid4

from django.contrib.auth.base_user import BaseUserManager
from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.utils.translation import gettext_lazy as _
from django.db import models

from .identifiers import STUDENT_NUMBER, SUPPORTER_CODE, login_name_for


class Role(models.TextChoices):
    ADMIN = "ADMIN", _("Administrator")
    STUDENT = "STUDENT", _("Student")
    SUPPORTER = "SUPPORTER", _("Supporter")


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, login_name, display_name, password=None, **extra_fields):
        role = extra_fields.get("role", Role.SUPPORTER)
        if role in {Role.STUDENT, Role.SUPPORTER}:
            login_name = login_name.removeprefix(f"{role.lower()}:")
        canonical_name = login_name_for(role, login_name)
        if canonical_name is None:
            raise ValueError("Invalid login name for the selected role.")
        extra_fields["role"] = role
        user = self.model(login_name=canonical_name, display_name=display_name, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, login_name, display_name, password=None, **extra_fields):
        if extra_fields.get("role", Role.ADMIN) != Role.ADMIN or extra_fields.get("is_superuser", True) is not True:
            raise ValueError("A superuser must be an administrator.")
        extra_fields.update(role=Role.ADMIN, is_superuser=True)
        return self.create_user(login_name, display_name, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    login_name = models.CharField("نام کاربری", max_length=80, unique=True)
    display_name = models.CharField("نام نمایشی", max_length=150)
    first_name = models.CharField("نام", max_length=150, blank=True)
    last_name = models.CharField("نام خانوادگی", max_length=150, blank=True)
    role = models.CharField("نقش", max_length=12, choices=Role.choices, default=Role.SUPPORTER)
    is_staff = models.BooleanField("دسترسی به مدیریت", default=False, editable=False)
    is_active = models.BooleanField("فعال", default=True)
    auth_version = models.PositiveIntegerField(default=0, editable=False)
    date_joined = models.DateTimeField("تاریخ عضویت", auto_now_add=True)

    USERNAME_FIELD = "login_name"
    REQUIRED_FIELDS = ["display_name"]
    objects = UserManager()

    class Meta:
        verbose_name = "کاربر"
        verbose_name_plural = "کاربران"
        constraints = [
            models.CheckConstraint(condition=models.Q(role__in=Role.values), name="account_known_role"),
            models.CheckConstraint(
                condition=models.Q(role=Role.ADMIN, is_staff=True)
                | (~models.Q(role=Role.ADMIN) & models.Q(is_staff=False, is_superuser=False)),
                name="account_admin_flags",
            ),
        ]

    def clean(self):
        super().clean()
        identifier = self.login_name.removeprefix(f"{self.role.lower()}:")
        canonical_name = login_name_for(self.role, identifier)
        if canonical_name is None:
            raise ValidationError({"login_name": "Invalid login name for the selected role."})
        # A migrated supporter may retain an unprefixed internal key. Their
        # profile, rather than that legacy key, controls admission.
        if self._state.adding or self.role != Role.SUPPORTER:
            self.login_name = canonical_name
        self.is_staff = self.role == Role.ADMIN

    def save(self, *args, **kwargs):
        self.is_staff = self.role == Role.ADMIN
        update_fields = kwargs.get("update_fields")
        if update_fields is not None and "role" in update_fields:
            kwargs["update_fields"] = {*update_fields, "is_staff"}
        return super().save(*args, **kwargs)

    def __str__(self):
        return self.display_name


class StudentProfile(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="student_profile", verbose_name="کاربر")
    student_number = models.CharField("شماره دانشجویی", max_length=10, unique=True, validators=[RegexValidator(STUDENT_NUMBER)])

    class Meta:
        verbose_name = "مشخصات دانشجو"
        verbose_name_plural = "مشخصات دانشجویان"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(student_number__regex=STUDENT_NUMBER),
                name="student_number_ten_digits",
            ),
        ]

    def __str__(self):
        return self.user.display_name


class SupporterProfile(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="supporter_profile", verbose_name="کاربر")
    supporter_code = models.CharField("شناسهٔ پشتیبان", max_length=64, unique=True, validators=[RegexValidator(SUPPORTER_CODE)])
    contact_email = models.EmailField("ایمیل", blank=True)
    contact_phone = models.CharField("تلفن", max_length=32, blank=True)

    class Meta:
        verbose_name = "مشخصات پشتیبان"
        verbose_name_plural = "مشخصات پشتیبانان"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(supporter_code__regex=SUPPORTER_CODE),
                name="supporter_code_format",
            ),
        ]

    def __str__(self):
        return self.user.display_name


class LoginQuota(models.Model):
    key = models.CharField(max_length=64, primary_key=True)
    attempts = models.PositiveIntegerField(default=0)
    expires_at = models.DateTimeField(db_index=True)
