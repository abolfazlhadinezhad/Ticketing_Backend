from django.conf import settings
from rest_framework.permissions import BasePermission

from .admin_entry import admin_binding
from .models import Role


def can_create_ticket(user):
    return user.role == Role.STUDENT


def user_capabilities(user):
    return {
        "can_create_ticket": can_create_ticket(user),
        "can_support_tickets": user.role == Role.SUPPORTER,
        "can_post_faq_answer": user.role in {Role.STUDENT, Role.SUPPORTER},
    }


class CanReadApiSchema(BasePermission):
    def has_permission(self, request, view):
        return settings.DEBUG or bool(admin_binding(request))
