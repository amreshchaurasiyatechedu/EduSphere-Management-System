from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum

from school.models import FeePayment

from .models import StudentFee


@transaction.atomic
def record_payment(*, student_fee_id, amount, payment_date, method, recorded_by, note=""):
    amount = Decimal(amount)
    student_fee = StudentFee.objects.select_for_update().select_related(
        "student",
        "fee_structure__category",
    ).get(pk=student_fee_id)
    paid = FeePayment.objects.filter(student_fee=student_fee).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")
    if amount <= 0:
        raise ValidationError({"amount": "Payment amount must be greater than zero."})
    if amount > student_fee.total_due - paid:
        raise ValidationError({"amount": "Payment cannot exceed the outstanding balance."})

    payment = FeePayment(
        student=student_fee.student,
        student_fee=student_fee,
        fee_type=student_fee.fee_structure.category.name,
        amount=amount,
        payment_date=payment_date,
        method=method,
        recorded_by=recorded_by,
        note=note,
    )
    payment.full_clean()
    payment.save()
    return payment
