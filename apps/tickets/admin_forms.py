from django import forms

from apps.accounts.models import Role, User
from apps.directory.models import Section, Subsection
from . import workflow
from .models import Priority, Status


class PersonField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return f"{obj.display_name} — {obj.login_name.split(':')[-1]}"


class SectionField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return f"{obj.system} / {obj.name}"


class SubsectionField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return f"{obj.section.system} / {obj.section} / {obj.name}"


class RouteForm(forms.Form):
    section = SectionField(label="سامانه و بخش", queryset=Section.objects.filter(
        is_active=True, system__is_active=True).select_related("system"))
    subsection = SubsectionField(label="زیربخش", required=False, queryset=Subsection.objects.filter(
        is_active=True, section__is_active=True, section__system__is_active=True).select_related("section__system"))
    assignee = PersonField(label="پشتیبان", required=False, empty_label="ارجاع به تیم",
                           queryset=User.objects.filter(role=Role.SUPPORTER, is_active=True).order_by("display_name"))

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
    field_order = ["owner", "subject", "section", "subsection", "assignee", "priority", "body"]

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
