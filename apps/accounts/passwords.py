from django.contrib.auth.hashers import check_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.views.decorators.debug import sensitive_variables
from rest_framework.exceptions import AuthenticationFailed, ErrorDetail, ValidationError

from .authentication import token_matches_user
from .models import User


@sensitive_variables("current_password", "new_password")
@transaction.atomic
def change_password(user_id, token, current_password, new_password):
    user = User.objects.select_for_update().filter(pk=user_id).first()
    if user is None or not token_matches_user(token, user):
        raise AuthenticationFailed("Invalid access token.", code="invalid_token")
    if not check_password(current_password, user.password):
        raise ValidationError({"current_password": ErrorDetail("Incorrect password.", code="wrong_password")})
    if current_password == new_password:
        raise ValidationError({"new_password": ErrorDetail("Choose a different password.", code="password_unchanged")})
    try:
        validate_password(new_password, user)
    except DjangoValidationError as error:
        raise ValidationError({"new_password": [
            ErrorDetail(message, code=item.code)
            for item in error.error_list
            for message in item.messages
        ]}) from None

    user.set_password(new_password)
    user.auth_version += 1
    user.save(update_fields=("password", "auth_version"))
