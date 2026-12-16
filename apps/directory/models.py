from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from apps.accounts.models import Role


class CatalogItem(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    name = models.CharField(max_length=150)
    slug = models.SlugField(max_length=120, allow_unicode=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True
        ordering = ["display_order", "name", "id"]

    def __str__(self):
        return self.name


class UniversitySystem(CatalogItem):
    slug = models.SlugField(max_length=120, unique=True, allow_unicode=True)
    icon = models.CharField(max_length=60, blank=True)


class Section(CatalogItem):
    system = models.ForeignKey(UniversitySystem, models.PROTECT, related_name="sections")

    class Meta(CatalogItem.Meta):
        constraints = [models.UniqueConstraint(fields=["system", "slug"], name="directory_section_slug")]


class Subsection(CatalogItem):
    section = models.ForeignKey(Section, models.PROTECT, related_name="subsections")

    class Meta(CatalogItem.Meta):
        constraints = [models.UniqueConstraint(fields=["section", "slug"], name="directory_subsection_slug")]


class SupportTeam(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    name = models.CharField(max_length=150, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name", "id"]

    def __str__(self):
        return self.name


class TeamMembership(models.Model):
    team = models.ForeignKey(SupportTeam, models.PROTECT, related_name="memberships")
    supporter = models.ForeignKey(
        settings.AUTH_USER_MODEL, models.PROTECT, related_name="support_memberships",
        limit_choices_to={"role": Role.SUPPORTER},
    )
    joined_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["team", "supporter"], name="directory_team_member")]

    def clean(self):
        if self.supporter_id and self.supporter.role != Role.SUPPORTER:
            raise ValidationError({"supporter": "Only supporters can be team members."})

    def __str__(self):
        return f"{self.team} · {self.supporter}"


class SupportAssignment(models.Model):
    team = models.ForeignKey(SupportTeam, models.PROTECT, related_name="assignments")
    section = models.ForeignKey(Section, models.PROTECT, null=True, blank=True)
    subsection = models.ForeignKey(Subsection, models.PROTECT, null=True, blank=True)
    dispatch_order = models.PositiveIntegerField(default=0)
    started_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(null=True, blank=True, editable=False)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(section__isnull=False, subsection__isnull=True)
                | models.Q(section__isnull=True, subsection__isnull=False),
                name="directory_assignment_one_destination",
            ),
            models.UniqueConstraint(
                fields=["team", "section"], condition=models.Q(ended_at__isnull=True, section__isnull=False),
                name="directory_live_section_assignment",
            ),
            models.UniqueConstraint(
                fields=["team", "subsection"], condition=models.Q(ended_at__isnull=True, subsection__isnull=False),
                name="directory_live_subsection_assignment",
            ),
        ]
        ordering = ["dispatch_order", "id"]

    def __str__(self):
        return f"{self.team} · {self.subsection or self.section}"
