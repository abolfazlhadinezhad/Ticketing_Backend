from django.core.exceptions import ValidationError
from django.db import transaction

from .identifiers import login_name_for
from .models import Role, StudentProfile, SupporterProfile, User


@transaction.atomic
def provision_academic_account(role, identifier, display_name, initial_password):
    login_name = login_name_for(role, identifier)
    if login_name is None or role not in {Role.STUDENT, Role.SUPPORTER}:
        raise ValidationError("Invalid academic identifier.")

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
        user = User.objects.create_user(identifier, display_name, initial_password, role=role)
    elif user.role != role:
        raise ValidationError("The identifier is already in use.")
    elif user.display_name != display_name:
        user.display_name = display_name
        user.save(update_fields=["display_name"])

    profile.objects.get_or_create(user=user, **identity)
    return created
