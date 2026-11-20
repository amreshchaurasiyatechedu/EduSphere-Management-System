from django import forms
from django.contrib.auth.forms import PasswordChangeForm, PasswordResetForm, SetPasswordForm
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from .access import accessible_students
from .models import Attendance, Department, Employee, FeePayment, InstitutionProfile, Student, Teacher, User


class StyledModelForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            css_class = "select-input" if isinstance(field.widget, forms.Select) else "form-input"
            field.widget.attrs["class"] = css_class


class StudentForm(StyledModelForm):
    class Meta:
        model = Student
        fields = [
            "admission_number",
            "first_name",
            "last_name",
            "email",
            "date_of_birth",
            "grade",
            "section",
            "guardian_name",
            "guardian_phone",
            "address",
            "photo",
            "status",
            "admitted_on",
        ]
        widgets = {
            "date_of_birth": forms.DateInput(attrs={"type": "date"}),
            "admitted_on": forms.DateInput(attrs={"type": "date"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["photo"].required = False
        self.fields["photo"].widget.attrs.update({"accept": "image/jpeg,image/png,image/webp"})

class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["first_name", "last_name", "email", "phone", "designation", "profile_photo"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not (self.instance.is_superuser or self.instance.role in {User.Role.SCHOOL_ADMIN, User.Role.SUPER_ADMIN}):
            for field_name in ("phone", "designation", "profile_photo"):
                self.fields.pop(field_name)
        else:
            self.fields["phone"].label = "Contact number"
            self.fields["designation"].help_text = "For example, Principal or School Administrator."
            self.fields["profile_photo"].help_text = "Optional. JPEG, PNG, or WebP; maximum 5 MB."
            self.fields["profile_photo"].widget.attrs["accept"] = "image/jpeg,image/png,image/webp"
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-input"


class AccountCreateForm(StyledModelForm):
    profile_type = forms.ChoiceField(
        choices=(("student", "Student"), ("teacher", "Teacher"), ("staff", "Staff")),
    )
    student_profile = forms.ModelChoiceField(queryset=Student.objects.all(), required=False)
    teacher_profile = forms.ModelChoiceField(queryset=Teacher.objects.all(), required=False)
    staff_profile = forms.ModelChoiceField(queryset=Employee.objects.all(), required=False)

    class Meta:
        model = User
        fields = [
            "username",
            "email",
            "first_name",
            "last_name",
            "role",
            "is_active",
            "profile_type",
            "student_profile",
            "teacher_profile",
            "staff_profile",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["student_profile"].queryset = Student.objects.filter(user__isnull=True)
        self.fields["teacher_profile"].queryset = Teacher.objects.filter(staff__user__isnull=True)
        self.fields["staff_profile"].queryset = Employee.objects.filter(user__isnull=True)
        self.fields["role"].choices = [
            (User.Role.STUDENT, "Student"),
            (User.Role.TEACHER, "Teacher"),
            (User.Role.STAFF, "Staff"),
        ]

    def clean_email(self):
        email = self.cleaned_data["email"].strip()
        if not email:
            raise ValidationError("An official email address is required.")
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError("This email address is already assigned to another account.")
        return email

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if User.objects.filter(username__iexact=username).exists():
            raise ValidationError("This username is already in use.")
        return username

    def clean(self):
        cleaned = super().clean()
        profile_type = cleaned.get("profile_type")
        role = cleaned.get("role")
        profile_field = {
            "student": "student_profile",
            "teacher": "teacher_profile",
            "staff": "staff_profile",
        }.get(profile_type)
        expected_role = {
            "student": User.Role.STUDENT,
            "teacher": User.Role.TEACHER,
            "staff": User.Role.STAFF,
        }.get(profile_type)
        if role != expected_role:
            self.add_error("role", "The assigned role must match the selected profile type.")
        if profile_field and not cleaned.get(profile_field):
            self.add_error(profile_field, "Select an available profile to link.")
        return cleaned


class AccountEditForm(StyledModelForm):
    class Meta:
        model = User
        fields = ["username", "email", "first_name", "last_name", "role", "is_active"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["role"].choices = [
            (User.Role.STUDENT, "Student"),
            (User.Role.TEACHER, "Teacher"),
            (User.Role.STAFF, "Staff"),
        ]
        self.fields["email"].required = True

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if User.objects.filter(username__iexact=username).exclude(pk=self.instance.pk).exists():
            raise ValidationError("This username is already in use.")
        return username

    def clean_email(self):
        email = self.cleaned_data["email"].strip()
        if not email:
            raise ValidationError("An official email address is required.")
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise ValidationError("This email address is already assigned to another account.")
        return email

    def clean_role(self):
        role = self.cleaned_data["role"]
        if hasattr(self.instance, "student_profile"):
            expected_role = User.Role.STUDENT
        elif hasattr(self.instance, "employee_profile"):
            employee = self.instance.employee_profile
            expected_role = User.Role.TEACHER if hasattr(employee, "teacher_profile") else User.Role.STAFF
        else:
            expected_role = self.instance.role
        if role != expected_role:
            raise ValidationError("An account's role must match its linked profile.")
        return role


class StyledPasswordChangeForm(PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)


class StyledPasswordResetForm(PasswordResetForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)


class StyledSetPasswordForm(SetPasswordForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _style_fields(self)


def _style_fields(form):
    for field in form.fields.values():
        field.widget.attrs["class"] = "form-input"


class EmployeeForm(StyledModelForm):
    class Meta:
        model = Employee
        fields = [
            "employee_id",
            "first_name",
            "last_name",
            "email",
            "phone",
            "designation",
            "photo",
            "department",
            "date_joined",
            "is_active",
        ]
        widgets = {"date_joined": forms.DateInput(attrs={"type": "date"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["department"].queryset = Department.objects.filter(is_active=True)
        self.fields["photo"].required = False
        self.fields["photo"].widget.attrs.update({"accept": "image/jpeg,image/png,image/webp"})


class TeacherForm(StyledModelForm):
    class Meta:
        model = Teacher
        fields = ["staff", "photo", "qualification", "specialization"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        staff = Employee.objects.filter(is_active=True, user__role=User.Role.TEACHER)
        if self.instance.pk:
            staff = staff | Employee.objects.filter(pk=self.instance.staff_id)
        else:
            staff = staff.exclude(teacher_profile__isnull=False)
        self.fields["staff"].queryset = staff.distinct()
        self.fields["staff"].widget.attrs["data-searchable"] = "true"
        self.fields["photo"].required = False
        self.fields["photo"].widget.attrs.update({"accept": "image/jpeg,image/png,image/webp"})


class InstitutionProfileForm(StyledModelForm):
    class Meta:
        model = InstitutionProfile
        fields = [
            "name",
            "logo",
            "contact_phone",
            "emergency_phone",
            "email",
            "address",
            "authorized_signatory",
            "signatory_title",
        ]
        widgets = {"address": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        logo_field = self.fields["logo"]
        logo_field.required = False
        logo_field.help_text = "Leave unchanged to keep the current logo. Choose a new file to replace it."
        logo_field.error_messages["contradiction"] = (
            "Choose either a new logo or remove the current logo, not both."
        )
        logo_field.widget.clear_checkbox_label = "Remove current logo"
        logo_field.widget.attrs.update({"accept": "image/jpeg,image/png,image/webp"})


class AttendanceForm(StyledModelForm):
    class Meta:
        model = Attendance
        fields = ["student", "date", "status", "note"]
        widgets = {"date": forms.DateInput(attrs={"type": "date"})}

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        students = Student.objects.filter(status=Student.Status.ENROLLED)
        if user is not None and user.role == User.Role.TEACHER and not user.is_superuser:
            students = students.filter(pk__in=accessible_students(user).values("pk"))
        self.fields["student"].queryset = students
        self.fields["student"].widget.attrs["data-searchable"] = "true"


class FeePaymentForm(StyledModelForm):
    class Meta:
        model = FeePayment
        fields = ["student", "student_fee", "fee_type", "amount", "payment_date", "method", "note"]
        widgets = {
            "payment_date": forms.DateInput(attrs={"type": "date"}),
            "amount": forms.NumberInput(attrs={"step": "0.01", "min": "0.01"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["student"].queryset = Student.objects.filter(status=Student.Status.ENROLLED)
        self.fields["student"].widget.attrs["data-searchable"] = "true"
        from apps.finance.models import StudentFee

        self.fields["student_fee"].queryset = StudentFee.objects.select_related(
            "student",
            "fee_structure__category",
        ).all()
        self.fields["student_fee"].required = False
        self.fields["student_fee"].widget.attrs["data-searchable"] = "true"
