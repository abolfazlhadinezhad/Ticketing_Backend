from rest_framework import serializers

from .models import Role


class LoginTypeSerializer(serializers.Serializer):
    login_type = serializers.ChoiceField(choices=Role.choices)


class LoginCredentialsSerializer(serializers.Serializer):
    password = serializers.CharField(max_length=128, trim_whitespace=False, write_only=True)

    def validate(self, attrs):
        if self.initial_data.keys() - self.fields.keys():
            raise serializers.ValidationError("Only credentials for the selected login type are accepted.")
        return attrs


class StudentLoginSerializer(LoginCredentialsSerializer):
    identifier_field = "student_id"
    login_type = serializers.ChoiceField(choices=[(Role.STUDENT.value, Role.STUDENT.label)])
    student_id = serializers.CharField(max_length=10, help_text="Ten-digit student number, including leading zeroes.")


class SupporterLoginSerializer(LoginCredentialsSerializer):
    identifier_field = "supporter_code"
    login_type = serializers.ChoiceField(choices=[(Role.SUPPORTER.value, Role.SUPPORTER.label)])
    supporter_code = serializers.CharField(max_length=64, help_text="Code on the authorized supporter roster.")


class AdminLoginSerializer(LoginCredentialsSerializer):
    identifier_field = "username"
    login_type = serializers.ChoiceField(choices=[(Role.ADMIN.value, Role.ADMIN.label)])
    username = serializers.CharField(max_length=64, help_text="Administrator account username.")


LOGIN_SERIALIZERS = {
    Role.STUDENT.value: StudentLoginSerializer,
    Role.SUPPORTER.value: SupporterLoginSerializer,
    Role.ADMIN.value: AdminLoginSerializer,
}


class CapabilitiesSerializer(serializers.Serializer):
    can_create_ticket = serializers.BooleanField()
    can_support_tickets = serializers.BooleanField()
    can_post_faq_answer = serializers.BooleanField()
    can_view_admin_dashboard = serializers.BooleanField()


class UserSelfSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    display_name = serializers.CharField()
    role = serializers.ChoiceField(choices=Role.choices)
    capabilities = CapabilitiesSerializer()


class SessionSerializer(serializers.Serializer):
    access = serializers.CharField()
    expires_in = serializers.IntegerField()
    user = UserSelfSerializer()


class LoginResultSerializer(SessionSerializer):
    csrf_token = serializers.CharField()


class CSRFSerializer(serializers.Serializer):
    csrf_token = serializers.CharField()


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField(max_length=128, trim_whitespace=False, write_only=True)
    new_password = serializers.CharField(max_length=128, trim_whitespace=False, write_only=True)
