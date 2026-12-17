from django.core.exceptions import ValidationError
from django.db import transaction

from .identifiers import login_name_for
from .models import Role, StudentProfile, SupporterProfile, User


def academic_name(first_name="", last_name="", *, full_name=""):
    first_name, last_name = first_name.strip(), last_name.strip()
    if not (first_name or last_name):
        parts = full_name.split(maxsplit=1)
        if len(parts) == 2:
            first_name, last_name = parts
    if not first_name or not last_name or len(first_name) + len(last_name) + 1 > 150:
        raise ValidationError("Enter both first and last names, up to 150 characters combined.")
    return first_name, last_name


@transaction.atomic
def provision_academic_account(role, identifier, first_name, last_name, initial_password):
    login_name = login_name_for(role, identifier)
    if login_name is None or role not in {Role.STUDENT, Role.SUPPORTER}:
        raise ValidationError("Invalid academic identifier.")
    first_name, last_name = academic_name(first_name, last_name)
    names = {"first_name": first_name, "last_name": last_name, "display_name": f"{first_name} {last_name}"}

    _, code = login_name.split(":", 1)
    profile, field = (
        (StudentProfile, "student_number") if role == Role.STUDENT else (SupporterProfile, "supporter_code")
    )
    identity = {field: code}
    existing_owner = profile.objects.filter(**identity).values_list("user_id", flat=True).first()
    accounts = User.objects.select_for_update()
    user = accounts.filter(pk=existing_owner).first() if existing_owner else accounts.filter(login_name=login_name).first()
    created = user is None
    if created:
        user = User.objects.create_user(identifier, password=initial_password, role=role, **names)
    elif user.role != role:
        raise ValidationError("The identifier is already in use.")
    elif any(getattr(user, field) != value for field, value in names.items()):
        for field, value in names.items():
            setattr(user, field, value)
        user.save(update_fields=names)

    profile.objects.get_or_create(user=user, **identity)
    return created
