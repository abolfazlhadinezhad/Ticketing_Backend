from rest_framework import serializers

from .models import Role


class LoginSerializer(serializers.Serializer):
    login_type = serializers.ChoiceField(choices=Role.choices)
    identifier = serializers.CharField(max_length=80)
    password = serializers.CharField(max_length=128, trim_whitespace=False, write_only=True)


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
