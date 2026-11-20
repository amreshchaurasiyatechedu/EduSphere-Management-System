from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Sum

from school.models import FeePayment


class TimestampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class FeeCategory(TimestampedModel):
    name = models.CharField(max_length=80, unique=True)
    code = models.CharField(max_length=24, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class FeeStructure(TimestampedModel):
    session = models.ForeignKey("academics.AcademicSession", on_delete=models.PROTECT, related_name="fee_structures")
    classroom = models.ForeignKey("academics.ClassRoom", on_delete=models.PROTECT, related_name="fee_structures")
    category = models.ForeignKey(FeeCategory, on_delete=models.PROTECT, related_name="fee_structures")
    amount = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    due_date = models.DateField()
    description = models.CharField(max_length=240, blank=True)

    class Meta:
        ordering = ["session__start_date", "classroom__name", "category__name"]
        constraints = [
            models.UniqueConstraint(
                fields=["session", "classroom", "category"],
                name="unique_session_class_fee_category",
            ),
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="fee_structure_amount_positive"),
        ]
        indexes = [models.Index(fields=["session", "classroom"], name="fee_structure_class_idx")]

    def clean(self):
        if self.session_id and self.classroom_id and self.classroom.session_id != self.session_id:
            raise ValidationError({"classroom": "The class and fee structure must belong to the same session."})

    def __str__(self):
        return f"{self.category} · {self.classroom} · {self.session}"


class StudentFee(TimestampedModel):
    student = models.ForeignKey("school.Student", on_delete=models.PROTECT, related_name="fee_assignments")
    fee_structure = models.ForeignKey(FeeStructure, on_delete=models.PROTECT, related_name="student_fees")
    amount_due = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.01"))],
        help_text="Leave blank to use the class fee structure amount.",
    )
    due_date = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["due_date", "student__last_name"]
        constraints = [
            models.UniqueConstraint(fields=["student", "fee_structure"], name="unique_student_fee_structure"),
            models.CheckConstraint(
                condition=models.Q(amount_due__isnull=True) | models.Q(amount_due__gt=0),
                name="student_fee_amount_positive",
            ),
        ]
        indexes = [models.Index(fields=["student", "due_date"], name="student_fee_due_idx")]

    def clean(self):
        if self.student_id and self.fee_structure_id:
            if not self.student.enrollments.filter(
                section__classroom__session_id=self.fee_structure.session_id,
                status="enrolled",
            ).exists():
                raise ValidationError({"student": "The student is not actively enrolled in this fee structure session."})

    @property
    def total_due(self):
        return self.amount_due if self.amount_due is not None else self.fee_structure.amount

    @property
    def amount_paid(self):
        return self.payments.aggregate(total=Sum("amount"))["total"] or Decimal("0.00")

    @property
    def balance_due(self):
        return max(self.total_due - self.amount_paid, Decimal("0.00"))

    @property
    def status(self):
        if self.balance_due == 0:
            return "paid"
        if self.amount_paid:
            return "partial"
        return "pending"

    def __str__(self):
        return f"{self.student} · {self.fee_structure.category}"


class Payment(FeePayment):
    class Meta:
        proxy = True
        verbose_name = "payment"
        verbose_name_plural = "payments"
