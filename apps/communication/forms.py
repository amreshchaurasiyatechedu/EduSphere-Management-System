from django import forms

from school.forms import StyledModelForm

from .models import Notice, Event


class NoticeForm(StyledModelForm):
    class Meta:
        model = Notice
        fields = ["title", "body", "target_role", "section", "publish_at", "expires_at", "is_published"]
        widgets = {
            "publish_at": forms.DateTimeInput(attrs={"type": "datetime-local"}),
            "expires_at": forms.DateTimeInput(attrs={"type": "datetime-local"}),
        }


class EventForm(StyledModelForm):
    class Meta:
        model = Event
        fields = ["title", "description", "starts_at", "ends_at", "location", "is_published"]
        widgets = {
            "starts_at": forms.DateTimeInput(attrs={"type": "datetime-local"}),
            "ends_at": forms.DateTimeInput(attrs={"type": "datetime-local"}),
        }
