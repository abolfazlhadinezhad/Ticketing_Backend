from django import forms

from apps.accounts.models import Role, User
from apps.directory.models import Section, Subsection, SupportAssignment, UniversitySystem
from apps.directory.routing import active_memberships
from . import workflow
from .models import Priority, Status


class PersonField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return f"{obj.display_name} — {obj.login_name.split(':')[-1]}"


class RouteForm(forms.Form):
    system = forms.ModelChoiceField(label="سامانه", empty_label="سامانه را انتخاب کنید",
                                    queryset=UniversitySystem.objects.filter(is_active=True))
    section = forms.ModelChoiceField(label="بخش", empty_label="بخش را انتخاب کنید",
                                     queryset=Section.objects.filter(is_active=True, system__is_active=True))
    subsection = forms.ModelChoiceField(label="زیربخش", required=False, empty_label="زیربخش را انتخاب کنید",
                                        queryset=Subsection.objects.filter(
                                            is_active=True, section__is_active=True, section__system__is_active=True))
    destination = forms.ChoiceField(label="ارسال به", choices=[
        ("", "گیرنده را انتخاب کنید"), ("team", "تیم پشتیبانی"), ("person", "پشتیبان خاص"),
    ])
    assignee = PersonField(label="پشتیبان", required=False, empty_label="پشتیبان را انتخاب کنید",
                           queryset=User.objects.filter(role=Role.SUPPORTER, is_active=True).order_by("display_name", "pk"))

    def route_options(self):
        # Keep the option lists in the authenticated admin page. The workflow rechecks routing on save.
        members = {}
        for team, person in active_memberships().values_list("team_id", "supporter_id"):
            members.setdefault(team, set()).add(person)
        routes = {}
        assignments = SupportAssignment.objects.filter(ended_at__isnull=True)
        for section, subsection, team in assignments.values_list("section_id", "subsection_id", "team_id"):
            if team in members:
                routes.setdefault(subsection or section, set()).update(members[team])
        ticket = getattr(self, "ticket", None)
        current = None
        if ticket:
            current = {
                "section": ticket.section_id, "subsection": ticket.subsection_id or "",
                "supporters": sorted(members.get(ticket.assigned_team_id, set())),
            }
        return {
            "current": current,
            "sections": {str(pk): parent for pk, parent in self.fields["section"].queryset.values_list("pk", "system_id")},
            "subsections": {str(pk): parent for pk, parent in self.fields["subsection"].queryset.values_list("pk", "section_id")},
            "supporters": {str(key): sorted(value) for key, value in routes.items()},
        }

    def clean(self):
        data = super().clean()
        system, section, subsection = (data.get(key) for key in ("system", "section", "subsection"))
        if section and system and section.system_id != system.pk:
            self.add_error("section", "بخش انتخاب‌شده متعلق به این سامانه نیست.")
        if section and subsection and subsection.section_id != section.pk:
            self.add_error("subsection", "زیربخش انتخاب‌شده متعلق به این بخش نیست.")
        unchanged = self.initial.get("section") == getattr(section, "pk", None) and not self.initial.get("subsection")
        if section and not unchanged and not subsection and self.fields["subsection"].queryset.filter(section=section).exists():
            self.add_error("subsection", "زیربخش را انتخاب کنید.")
        if data.get("destination") == "person" and not data.get("assignee"):
            self.add_error("assignee", "پشتیبان را انتخاب کنید.")
        if data.get("destination") == "team" and data.get("assignee"):
            self.add_error("destination", "برای ارسال به تیم، پشتیبان خاص انتخاب نکنید.")
        return data

    def route(self):
        data = self.cleaned_data
        return {
            "system_id": data["section"].system_id, "section_id": data["section"].pk,
            "subsection_id": getattr(data["subsection"], "pk", None),
            "assignee_id": getattr(data["assignee"], "pk", None),
        }


class CreateTicketForm(RouteForm):
    owner = PersonField(label="دانشجوی صاحب تیکت", queryset=User.objects.filter(
        role=Role.STUDENT, is_active=True).order_by("display_name"))
    subject = forms.CharField(label="موضوع", max_length=200)
    priority = forms.ChoiceField(label="اولویت", choices=Priority.choices, initial=Priority.NORMAL)
    body = forms.CharField(label="شرح درخواست", max_length=10000, widget=forms.Textarea)
    field_order = ["owner", "subject", "system", "section", "subsection", "destination", "assignee", "priority", "body"]

    def create(self, actor):
        data = self.cleaned_data
        ticket = workflow.initial_ticket(data["owner"], {**data, **self.route()}, operator=actor)
        workflow.add_message(ticket, actor, data["body"], initial=True)
        return ticket


class UpdateTicketForm(RouteForm):
    priority = forms.ChoiceField(label="اولویت", choices=Priority.choices)
    status = forms.ChoiceField(label="وضعیت")
    reason = forms.CharField(label="دلیل انتقال به بخش دیگر", required=False, max_length=500)
    body = forms.CharField(label="پاسخ به دانشجو", required=False, max_length=10000, widget=forms.Textarea)
    version = forms.CharField(widget=forms.HiddenInput)

    def __init__(self, ticket, *args):
        self.ticket = ticket
        super().__init__(*args, initial={
            "system": ticket.section.system_id, "destination": "person" if ticket.assignee_id else "team",
            "priority": ticket.priority, "status": ticket.status, "section": ticket.section_id,
            "subsection": ticket.subsection_id, "assignee": ticket.assignee_id,
            "version": ticket.updated_at.isoformat(),
        })
        allowed = [ticket.status, *workflow.TRANSITIONS[ticket.status]]
        self.fields["status"].choices = [(value, Status(value).label) for value in allowed]
        if ticket.status not in workflow.CONVERSATION:
            del self.fields["body"]
        else:
            self.fields["body"].help_text = "با ارسال پاسخ، وضعیت به منتظر پاسخ دانشجو تغییر می‌کند."

    def clean(self):
        data = super().clean()
        if data.get("version") != self.ticket.updated_at.isoformat():
            raise forms.ValidationError("این تیکت تغییر کرده است. صفحه را دوباره بارگذاری کنید.")
        if self.moving and not data.get("reason"):
            self.add_error("reason", "دلیل انتقال را وارد کنید.")
        if data.get("body") and data.get("status") not in (self.ticket.status, Status.WAITING_FOR_STUDENT):
            self.add_error("status", "تغییر وضعیت را جدا از ارسال پاسخ انجام دهید.")
        return data

    @property
    def moving(self):
        return bool({"section", "subsection"}.intersection(self.changed_data))

    def apply(self, actor):
        ticket, data = self.ticket, self.cleaned_data
        if self.moving:
            workflow.transfer(ticket, actor, {**self.route(), "reason": data["reason"]})
        elif "assignee" in self.changed_data:
            workflow.assign(ticket, actor, self.route()["assignee_id"])
        workflow.change_priority(ticket, actor, data["priority"])
        if data.get("body"):
            workflow.add_message(ticket, actor, data["body"])
        else:
            workflow.change_status(ticket, actor, data["status"])
