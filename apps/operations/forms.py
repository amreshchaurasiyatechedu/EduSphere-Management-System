from django import forms

from school.forms import StyledModelForm

from .models import LeaveApplication


class LeaveApplicationForm(StyledModelForm):
    class Meta:
        model = LeaveApplication
        fields = ["staff", "start_date", "end_date", "reason", "status"]
        widgets = {
            "start_date": forms.DateInput(attrs={"type": "date"}),
            "end_date": forms.DateInput(attrs={"type": "date"}),
        }
