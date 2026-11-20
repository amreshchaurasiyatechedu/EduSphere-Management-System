from django import forms

from school.forms import StyledModelForm

from .models import FeeCategory, FeeStructure, StudentFee


class FeeCategoryForm(StyledModelForm):
    class Meta:
        model = FeeCategory
        fields = ["name", "code", "description", "is_active"]


class FeeStructureForm(StyledModelForm):
    class Meta:
        model = FeeStructure
        fields = ["session", "classroom", "category", "amount", "due_date", "description"]
        widgets = {
            "due_date": forms.DateInput(attrs={"type": "date"}),
            "amount": forms.NumberInput(attrs={"step": "0.01", "min": "0.01"}),
        }


class StudentFeeForm(StyledModelForm):
    class Meta:
        model = StudentFee
        fields = ["student", "fee_structure", "amount_due", "due_date"]
        widgets = {
            "amount_due": forms.NumberInput(attrs={"step": "0.01", "min": "0.01"}),
            "due_date": forms.DateInput(attrs={"type": "date"}),
        }
