from django.conf import settings
from rest_framework.permissions import BasePermission

from .models import Role


def can_create_ticket(user):
    return user.role == Role.STUDENT


def user_capabilities(user):
    return {
        "can_create_ticket": can_create_ticket(user),
        "can_support_tickets": user.role in {Role.SUPPORTER, Role.ADMIN},
        "can_post_faq_answer": user.role in {Role.STUDENT, Role.SUPPORTER},
        "can_view_admin_dashboard": user.role == Role.ADMIN and user.is_staff,
    }


class IsAdministrator(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return user.is_authenticated and user.is_active and user_capabilities(user)["can_view_admin_dashboard"]


class CanReadApiSchema(IsAdministrator):
    def has_permission(self, request, view):
        return settings.DEBUG or super().has_permission(request, view)
