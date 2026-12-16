from django.core.exceptions import ValidationError
from django.db import transaction

from .identifiers import login_name_for
from .models import ProfessorProfile, Role, StudentProfile, User


@transaction.atomic
def provision_academic_account(role, identifier, display_name, initial_password):
    login_name = login_name_for(role, identifier)
    if login_name is None or role not in {Role.STUDENT, Role.PROFESSOR}:
        raise ValidationError("Invalid academic identifier.")

    user = User.objects.select_for_update().filter(login_name=login_name).first()
    created = user is None
    if created:
        user = User.objects.create_user(identifier, display_name, initial_password, role=role)
    elif user.role != role:
        raise ValidationError("The identifier is already in use.")
    elif user.display_name != display_name:
        user.display_name = display_name
        user.save(update_fields=["display_name"])

    _, code = login_name.split(":", 1)
    if role == Role.STUDENT:
        StudentProfile.objects.get_or_create(user=user, student_number=code)
    else:
        ProfessorProfile.objects.get_or_create(user=user, professor_code=code)
    return created
