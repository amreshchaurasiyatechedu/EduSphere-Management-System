import uuid
import secrets

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils import timezone

from .uploads import (
    institution_logo_upload_to,
    staff_photo_upload_to,
    student_photo_upload_to,
    teacher_photo_upload_to,
    user_photo_upload_to,
    validate_profile_photo,
    validate_student_photo,
)


def make_receipt_number():
    return f"ES-{timezone.localdate():%Y%m%d}-{uuid.uuid4().hex[:8].upper()}"


def make_digital_id_token():
    return secrets.token_urlsafe(32)


def make_digital_id_number():
    return f"ES-ID-{secrets.token_hex(6).upper()}"


class User(AbstractUser):
    class Role(models.TextChoices):
        SUPER_ADMIN = "super_admin", "Super Admin"
        SCHOOL_ADMIN = "school_admin", "School Admin"
        TEACHER = "teacher", "Teacher"
        STUDENT = "student", "Student"
        PARENT = "parent", "Parent"
        ACCOUNTANT = "accountant", "Accountant"
        STAFF = "staff", "Staff"

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.STUDENT)
    must_change_password = models.BooleanField(default=False)
    phone = models.CharField(max_length=32, blank=True)
    designation = models.CharField(max_length=100, blank=True)
    profile_photo = models.ImageField(
        upload_to=user_photo_upload_to,
        blank=True,
        validators=[validate_profile_photo],
    )
    official_email_key = models.GeneratedField(
        expression=models.Case(
            models.When(email="", then=models.Value(None)),
            default=Lower("email"),
            output_field=models.CharField(max_length=254),
        ),
        output_field=models.CharField(max_length=254),
        db_persist=False,
        max_length=254,
        unique=True,
    )
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.get_full_name() or self.username

    @property
    def role_label(self):
        if self.is_superuser or self.role == self.Role.SUPER_ADMIN:
            return self.Role.SUPER_ADMIN.label
        return self.get_role_display()


class LoginThrottle(models.Model):
    key = models.CharField(max_length=64, primary_key=True)
    failures = models.PositiveSmallIntegerField(default=0)
    window_started_at = models.DateTimeField()
    locked_until = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["locked_until"], name="login_throttle_lock_idx")]


class Student(models.Model):
    class Status(models.TextChoices):
        ENROLLED = "enrolled", "Enrolled"
        GRADUATED = "graduated", "Graduated"
        WITHDRAWN = "withdrawn", "Withdrawn"

    admission_number = models.CharField(max_length=24, unique=True)
    first_name = models.CharField(max_length=80)
    last_name = models.CharField(max_length=80)
    email = models.EmailField(blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    grade = models.CharField(max_length=40)
    section = models.CharField(max_length=12, blank=True)
    guardian_name = models.CharField(max_length=160)
    guardian_phone = models.CharField(max_length=32)
    address = models.TextField(blank=True, default="")
    photo = models.ImageField(
        upload_to=student_photo_upload_to,
        blank=True,
        validators=[validate_student_photo],
    )
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="student_profile",
        limit_choices_to={"role": User.Role.STUDENT},
    )
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ENROLLED)
    admitted_on = models.DateField(default=timezone.localdate)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["last_name", "first_name"]
        indexes = [
            models.Index(fields=["status", "grade"], name="student_status_grade_idx"),
        ]

    def __str__(self):
        return f"{self.first_name} {self.last_name}"

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}"


class InstitutionProfile(models.Model):
    singleton_key = models.CharField(max_length=16, default="default", unique=True, editable=False)
    name = models.CharField(max_length=160, default="EduSphere Academy")
    logo = models.ImageField(
        upload_to=institution_logo_upload_to,
        blank=True,
        validators=[validate_profile_photo],
    )
    contact_phone = models.CharField(max_length=32, blank=True)
    emergency_phone = models.CharField(max_length=32, blank=True)
    email = models.EmailField(blank=True)
    address = models.TextField(blank=True)
    authorized_signatory = models.CharField(max_length=160, blank=True)
    signatory_title = models.CharField(max_length=100, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "institution profile"
        verbose_name_plural = "institution profile"

    def __str__(self):
        return self.name


class DigitalIDCard(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="digital_id_cards",
    )
    session = models.ForeignKey(
        "academics.AcademicSession",
        on_delete=models.PROTECT,
        related_name="digital_id_cards",
    )
    card_number = models.CharField(max_length=24, unique=True, default=make_digital_id_number, editable=False)
    token = models.CharField(max_length=64, unique=True, default=make_digital_id_token, editable=False)
    issued_at = models.DateTimeField(default=timezone.now, editable=False)
    valid_until = models.DateField()
    identity_snapshot = models.JSONField(default=dict, blank=True, editable=False)
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="digital_id_cards_issued",
    )
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-issued_at"]
        indexes = [models.Index(fields=["user", "issued_at"], name="digital_id_user_issue_idx")]
        permissions = [
            ("view_digital_id_sensitive_details", "Can view sensitive details on digital ID verification"),
        ]

    def __str__(self):
        return f"{self.card_number} · {self.user}"


class Department(models.Model):
    name = models.CharField(max_length=80, unique=True)
    code = models.CharField(max_length=20, unique=True, blank=True, null=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.code:
            self.code = None
        super().save(*args, **kwargs)


class Employee(models.Model):
    employee_id = models.CharField(max_length=24, unique=True)
    first_name = models.CharField(max_length=80)
    last_name = models.CharField(max_length=80)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=32, blank=True)
    designation = models.CharField(max_length=100)
    photo = models.ImageField(
        upload_to=staff_photo_upload_to,
        blank=True,
        validators=[validate_profile_photo],
    )
    department = models.ForeignKey(
        Department,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="staff_members",
    )
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="employee_profile",
        limit_choices_to={"role__in": [User.Role.TEACHER, User.Role.STAFF]},
    )
    date_joined = models.DateField(default=timezone.localdate)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["last_name", "first_name"]
        verbose_name = "staff member"
        verbose_name_plural = "staff"

    def __str__(self):
        return f"{self.first_name} {self.last_name}"


class Staff(Employee):
    class Meta:
        proxy = True
        verbose_name = "staff member"
        verbose_name_plural = "staff"


class Teacher(models.Model):
    staff = models.OneToOneField(Employee, on_delete=models.CASCADE, related_name="teacher_profile")
    photo = models.ImageField(
        upload_to=teacher_photo_upload_to,
        blank=True,
        validators=[validate_profile_photo],
    )
    qualification = models.CharField(max_length=160, blank=True)
    specialization = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["staff__last_name", "staff__first_name"]

    def clean(self):
        if self.staff_id and self.staff.user_id and self.staff.user.role != User.Role.TEACHER:
            raise ValidationError({"staff": "Teacher profiles must be linked to a Teacher account."})

    def __str__(self):
        return str(self.staff)


class Parent(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="parent_profile",
        limit_choices_to={"role": User.Role.PARENT},
    )
    phone = models.CharField(max_length=32, blank=True)
    address = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["user__last_name", "user__first_name"]

    def clean(self):
        if self.user_id and self.user.role != User.Role.PARENT:
            raise ValidationError({"user": "Parent profiles must be linked to a Parent account."})

    def __str__(self):
        return str(self.user)


class ParentStudent(models.Model):
    parent = models.ForeignKey(
        Parent,
        on_delete=models.CASCADE,
        related_name="child_links",
    )
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="parent_links")
    relationship = models.CharField(max_length=40, blank=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ["student__last_name", "student__first_name"]
        constraints = [
            models.UniqueConstraint(fields=["parent", "student"], name="unique_parent_student_link")
        ]

    def clean(self):
        if self.parent_id and self.parent.user.role != User.Role.PARENT:
            raise ValidationError({"parent": "Linked accounts must have the Parent role."})

    def __str__(self):
        return f"{self.parent} · {self.student}"


class TeacherGroupAssignment(models.Model):
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="teaching_groups",
        limit_choices_to={"role": User.Role.TEACHER},
    )
    grade = models.CharField(max_length=40)
    section = models.CharField(max_length=12, blank=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ["grade", "section"]
        constraints = [
            models.UniqueConstraint(
                fields=["teacher", "grade", "section"],
                name="unique_teacher_group_assignment",
            )
        ]

    def clean(self):
        if self.teacher_id and self.teacher.role != User.Role.TEACHER:
            raise ValidationError({"teacher": "Only teacher accounts can receive class assignments."})
        if not self.grade.strip():
            raise ValidationError({"grade": "A grade is required for a teacher assignment."})

    def __str__(self):
        group = f"{self.grade} · {self.section}" if self.section else self.grade
        return f"{self.teacher} · {group}"


class Attendance(models.Model):
    class Status(models.TextChoices):
        PRESENT = "present", "Present"
        ABSENT = "absent", "Absent"
        LATE = "late", "Late"
        EXCUSED = "excused", "Excused"

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="attendance_records")
    date = models.DateField(default=timezone.localdate)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PRESENT)
    note = models.CharField(max_length=240, blank=True)
    marked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="attendance_marked",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "student__last_name", "student__first_name"]
        indexes = [models.Index(fields=["date", "status"], name="attendance_date_status_idx")]
        constraints = [
            models.UniqueConstraint(fields=["student", "date"], name="unique_student_attendance_per_day")
        ]

    def __str__(self):
        return f"{self.student} · {self.date} · {self.get_status_display()}"


class FeePayment(models.Model):
    class Method(models.TextChoices):
        CASH = "cash", "Cash"
        BANK_TRANSFER = "bank_transfer", "Bank transfer"
        CARD = "card", "Card"
        ONLINE = "online", "Online"

    receipt_number = models.CharField(max_length=24, unique=True, default=make_receipt_number, editable=False)
    student = models.ForeignKey(Student, on_delete=models.PROTECT, related_name="fee_payments")
    student_fee = models.ForeignKey(
        "finance.StudentFee",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="payments",
    )
    fee_type = models.CharField(max_length=80, default="Tuition fee")
    amount = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0.01)])
    payment_date = models.DateField(default=timezone.localdate)
    method = models.CharField(max_length=20, choices=Method.choices, default=Method.CASH)
    note = models.CharField(max_length=240, blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="fee_payments_recorded",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-payment_date", "-created_at"]
        indexes = [models.Index(fields=["payment_date", "student"], name="payment_date_student_idx")]
        constraints = [
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="fee_payment_amount_positive"),
        ]

    def __str__(self):
        return f"{self.receipt_number} · {self.student} · {self.amount}"

    def clean(self):
        if self.student_fee_id:
            if self.student_fee.student_id != self.student_id:
                raise ValidationError({"student_fee": "The fee assignment must belong to the selected student."})
            paid = self.student_fee.payments.exclude(pk=self.pk).aggregate(total=models.Sum("amount"))["total"] or 0
            if self.amount is not None and self.amount > self.student_fee.total_due - paid:
                raise ValidationError({"amount": "Payment cannot exceed the outstanding balance."})


